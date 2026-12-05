
from flask import (
    Flask,
    render_template,
    redirect,
    url_for,
    flash,
    request,
    Response
)

from flask_login import (
    LoginManager,
    login_user,
    logout_user,
    login_required,
    current_user
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from prometheus_client import (
    Counter,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST
)

from models import db, User, Post, Comment

from forms import (
    RegisterForm,
    LoginForm,
    PostForm,
    EditProfileForm
)

import os
import uuid
import time
import logging
import platform


# ======================================================
# APP CONFIGURATION
# ======================================================

app = Flask(__name__)

BASE_DIR = os.path.abspath(
    os.path.dirname(__file__)
)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY",
    "change-me-in-production"
)

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL",
    "sqlite:///social.db"
)

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

app.config["UPLOAD_FOLDER"] = os.path.join(
    BASE_DIR,
    "static",
    "uploads"
)

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

db.init_app(app)


# ======================================================
# LOGIN
# ======================================================

login_manager = LoginManager()

login_manager.login_view = "login"

login_manager.init_app(app)


@login_manager.user_loader
def load_user(user_id):

    return db.session.get(
        User,
        int(user_id)
    )


# ======================================================
# LOGGING
# ======================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

logger = logging.getLogger(__name__)


# ======================================================
# FILE UPLOADS
# ======================================================

ALLOWED_EXTENSIONS = {
    "png",
    "jpg",
    "jpeg",
    "gif"
}


def allowed_file(filename):

    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower()
        in ALLOWED_EXTENSIONS
    )


def save_picture(file):

    if not file or not file.filename:
        return None

    if not allowed_file(file.filename):

        logger.warning(
            f"Rejected file upload: {file.filename}"
        )

        return None

    extension = file.filename.rsplit(
        ".",
        1
    )[1].lower()

    filename = f"{uuid.uuid4().hex}.{extension}"

    upload_folder = app.config["UPLOAD_FOLDER"]

    os.makedirs(
        upload_folder,
        exist_ok=True
    )

    filepath = os.path.join(
        upload_folder,
        filename
    )

    try:

        file.save(filepath)

        if not os.path.exists(filepath):
            return None

        logger.info(
            f"Image saved successfully: {filepath}"
        )

        return filename

    except Exception:

        logger.exception(
            "Error while saving uploaded image"
        )

        return None


# ======================================================
# PROMETHEUS METRICS
# ======================================================

REQUEST_COUNT = Counter(
    "app_requests_total",
    "Total application requests",
    ["method", "endpoint", "status"]
)

REQUEST_LATENCY = Histogram(
    "app_request_duration_seconds",
    "Request latency",
    ["endpoint"]
)


@app.before_request
def before_request():

    request.start_time = time.perf_counter()


@app.after_request
def after_request(response):

    endpoint = request.endpoint or "unknown"

    if endpoint != "metrics":

        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=endpoint,
            status=response.status_code
        ).inc()

        duration = (
            time.perf_counter() - request.start_time
        )

        REQUEST_LATENCY.labels(
            endpoint=endpoint
        ).observe(duration)

    return response


@app.route("/metrics")
def metrics():

    return Response(
        generate_latest(),
        mimetype=CONTENT_TYPE_LATEST
    )


# ======================================================
# HEALTH CHECKS
# ======================================================

@app.route("/health")
def health():

    return {
        "status": "healthy"
    }, 200


@app.route("/ready")
def ready():

    try:

        db.session.execute(
            db.text("SELECT 1")
        )

        return {
            "status": "ready"
        }, 200

    except Exception:

        logger.exception(
            "Database readiness check failed"
        )

        return {
            "status": "not ready"
        }, 500


@app.route("/info")
def info():

    return {
        "hostname": platform.node(),
        "environment": os.environ.get(
            "ENVIRONMENT",
            "development"
        ),
        "version": os.environ.get(
            "APP_VERSION",
            "1.0.0"
        )
    }, 200


# ======================================================
# REGISTRATION
# ======================================================

@app.route(
    "/register",
    methods=["GET", "POST"]
)
def register():

    form = RegisterForm()

    if form.validate_on_submit():

        existing_user = User.query.filter_by(
            username=form.username.data
        ).first()

        if existing_user:

            flash("Username already exists")

            return redirect(
                url_for("register")
            )

        hashed_password = generate_password_hash(
            form.password.data
        )

        user = User(
            username=form.username.data,
            password=hashed_password
        )

        db.session.add(user)
        db.session.commit()

        logger.info(
            f"User registered: {user.username}"
        )

        flash("Registration successful")

        return redirect(
            url_for("login")
        )

    return render_template(
        "register.html",
        form=form
    )


# ======================================================
# LOGIN
# ======================================================

@app.route(
    "/login",
    methods=["GET", "POST"]
)
def login():

    form = LoginForm()

    if form.validate_on_submit():

        user = User.query.filter_by(
            username=form.username.data
        ).first()

        if user and check_password_hash(
            user.password,
            form.password.data
        ):

            login_user(user)

            logger.info(
                f"User logged in: {user.username}"
            )

            return redirect(
                url_for("index")
            )

        flash("Invalid username or password")

    return render_template(
        "login.html",
        form=form
    )


# ======================================================
# LOGOUT
# ======================================================

@app.route("/logout")
@login_required
def logout():

    logout_user()

    return redirect(
        url_for("login")
    )


# ======================================================
# MAIN FEED
# ======================================================

@app.route(
    "/",
    methods=["GET", "POST"]
)
@login_required
def index():

    form = PostForm()

    if form.validate_on_submit():

        image_file = None

        if form.image.data:

            image_file = save_picture(
                form.image.data
            )

            if not image_file:

                flash(
                    "The image could not be uploaded."
                )

        post = Post(
            content=form.content.data,
            image=image_file,
            user_id=current_user.id
        )

        db.session.add(post)
        db.session.commit()

        logger.info(
            f"Post created by {current_user.username}"
        )

        return redirect(
            url_for("index")
        )

    followed_users = current_user.followed.all()

    followed_ids = [
        user.id
        for user in followed_users
    ]

    followed_ids.append(current_user.id)

    posts = (
        Post.query
        .filter(Post.user_id.in_(followed_ids))
        .order_by(Post.id.desc())
        .all()
    )

    return render_template(
        "index.html",
        form=form,
        posts=posts
    )


# ======================================================
# SEARCH USERS
# ======================================================

@app.route("/search")
@login_required
def search_users():

    query = request.args.get(
        "q",
        ""
    ).strip()

    users = []

    if query:

        users = (
            User.query
            .filter(
                User.username.ilike(f"%{query}%")
            )
            .filter(
                User.id != current_user.id
            )
            .order_by(
                User.username.asc()
            )
            .limit(30)
            .all()
        )

    return render_template(
        "search.html",
        users=users,
        query=query
    )


# ======================================================
# PROFILE
# ======================================================

@app.route("/profile/<username>")
@login_required
def profile(username):

    user = User.query.filter_by(
        username=username
    ).first_or_404()

    return render_template(
        "profile.html",
        user=user
    )


# ======================================================
# EDIT PROFILE
# ======================================================

@app.route(
    "/edit_profile",
    methods=["GET", "POST"]
)
@login_required
def edit_profile():

    form = EditProfileForm()

    if form.validate_on_submit():

        current_user.bio = form.bio.data

        if form.profile_pic.data:

            picture = save_picture(
                form.profile_pic.data
            )

            if picture:
                current_user.profile_pic = picture

        db.session.commit()

        flash("Profile updated successfully")

        return redirect(
            url_for(
                "profile",
                username=current_user.username
            )
        )

    return render_template(
        "edit_profile.html",
        form=form
    )


# ======================================================
# FOLLOW USER
# ======================================================

@app.route(
    "/follow/<int:user_id>",
    methods=["GET", "POST"]
)
@login_required
def follow(user_id):

    user = db.get_or_404(
        User,
        user_id
    )

    if user.id == current_user.id:

        flash("You cannot follow yourself")

    elif not current_user.is_following(user):

        current_user.followed.append(user)

        db.session.commit()

        flash(
            f"You are now following {user.username}"
        )

    return redirect(
        request.referrer
        or url_for(
            "profile",
            username=user.username
        )
    )


# ======================================================
# UNFOLLOW USER
# ======================================================

@app.route(
    "/unfollow/<int:user_id>",
    methods=["GET", "POST"]
)
@login_required
def unfollow(user_id):

    user = db.get_or_404(
        User,
        user_id
    )

    if current_user.is_following(user):

        current_user.followed.remove(user)

        db.session.commit()

        flash(
            f"You unfollowed {user.username}"
        )

    return redirect(
        request.referrer
        or url_for(
            "profile",
            username=user.username
        )
    )


# ======================================================
# LIKE POST
# ======================================================

@app.route("/like/<int:post_id>")
@login_required
def like(post_id):

    post = db.get_or_404(
        Post,
        post_id
    )

    if current_user not in post.liked_by:

        post.liked_by.append(current_user)

        db.session.commit()

    return redirect(
        request.referrer
        or url_for("index")
    )


# ======================================================
# UNLIKE POST
# ======================================================

@app.route("/unlike/<int:post_id>")
@login_required
def unlike(post_id):

    post = db.get_or_404(
        Post,
        post_id
    )

    if current_user in post.liked_by:

        post.liked_by.remove(current_user)

        db.session.commit()

    return redirect(
        request.referrer
        or url_for("index")
    )


# ======================================================
# COMMENTS
# ======================================================

@app.route(
    "/comment/<int:post_id>",
    methods=["POST"]
)
@login_required
def comment(post_id):

    post = db.get_or_404(
        Post,
        post_id
    )

    comment_text = request.form.get(
        "text",
        ""
    ).strip()

    if comment_text:

        if len(comment_text) > 300:

            flash(
                "Comments cannot exceed 300 characters."
            )

        else:

            new_comment = Comment(
                text=comment_text,
                user_id=current_user.id,
                post_id=post.id
            )

            db.session.add(new_comment)
            db.session.commit()

    return redirect(
        request.referrer
        or url_for("index")
    )


# ======================================================
# APPLICATION ENTRYPOINT
# ======================================================

if __name__ == "__main__":

    os.makedirs(
        app.config["UPLOAD_FOLDER"],
        exist_ok=True
    )

    with app.app_context():

        db.create_all()

    port = int(
        os.environ.get(
            "PORT",
            3100
        )
    )

    logger.info(
        f"Starting application on port {port}"
    )

    app.run(
        host="0.0.0.0",
        port=port
    )
