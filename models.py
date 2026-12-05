
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin

db = SQLAlchemy()


# ======================================================
# FOLLOWERS
# ======================================================

followers = db.Table(
    "followers",
    db.Column(
        "follower_id",
        db.Integer,
        db.ForeignKey("user.id"),
        primary_key=True
    ),
    db.Column(
        "followed_id",
        db.Integer,
        db.ForeignKey("user.id"),
        primary_key=True
    )
)


# ======================================================
# LIKES
# ======================================================

likes = db.Table(
    "likes",
    db.Column(
        "user_id",
        db.Integer,
        db.ForeignKey("user.id"),
        primary_key=True
    ),
    db.Column(
        "post_id",
        db.Integer,
        db.ForeignKey("post.id"),
        primary_key=True
    )
)


# ======================================================
# USER
# ======================================================

class User(UserMixin, db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    username = db.Column(
        db.String(50),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(200),
        nullable=False
    )

    bio = db.Column(
        db.String(300),
        default=""
    )

    profile_pic = db.Column(
        db.String(200),
        default="default.png"
    )

    posts = db.relationship(
        "Post",
        backref="author",
        lazy=True
    )

    followed = db.relationship(
        "User",
        secondary=followers,
        primaryjoin=(followers.c.follower_id == id),
        secondaryjoin=(followers.c.followed_id == id),
        backref=db.backref(
            "followers_list",
            lazy="dynamic"
        ),
        lazy="dynamic"
    )

    def is_following(self, user):

        return self.followed.filter(
            followers.c.followed_id == user.id
        ).first() is not None


# ======================================================
# POST
# ======================================================

class Post(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    content = db.Column(
        db.Text,
        nullable=False
    )

    image = db.Column(
        db.String(200)
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    comments = db.relationship(
        "Comment",
        backref="post",
        lazy=True,
        cascade="all, delete-orphan"
    )

    liked_by = db.relationship(
        "User",
        secondary=likes,
        backref="liked_posts",
        lazy=True
    )

    def is_liked_by(self, user):

        return user in self.liked_by


# ======================================================
# COMMENT
# ======================================================

class Comment(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    text = db.Column(
        db.String(300),
        nullable=False
    )

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )

    post_id = db.Column(
        db.Integer,
        db.ForeignKey("post.id"),
        nullable=False
    )

    author = db.relationship(
        "User",
        backref="comments"
    )
