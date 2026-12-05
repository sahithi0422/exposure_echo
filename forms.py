"""WTForms definitions. Flask-WTF also provides the CSRF protection."""

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    FloatField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    InputRequired,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from services.fallback_classifier import ALLOWED_CATEGORIES

STATUS_CHOICES = ["Pending", "Under Review", "Resolved", "Rejected"]


class RegistrationForm(FlaskForm):
    name = StringField(
        "Full name",
        validators=[DataRequired(), Length(min=2, max=80)],
    )
    email = StringField(
        "Email address",
        validators=[DataRequired(), Email(), Length(max=254)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=8, max=128)],
    )
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    submit = SubmitField("Create account")

    def validate_name(self, field):
        if not field.data or not field.data.strip():
            raise ValidationError("Please enter your full name.")


class LoginForm(FlaskForm):
    email = StringField(
        "Email address",
        validators=[DataRequired(), Email(), Length(max=254)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(max=128)],
    )
    submit = SubmitField("Log in")


class ReportForm(FlaskForm):
    description = TextAreaField(
        "What did you observe?",
        validators=[DataRequired(), Length(min=15, max=2000)],
    )
    category = SelectField(
        "Category (optional manual override)",
        choices=[("", "Classify automatically")] + [(c, c) for c in ALLOWED_CATEGORIES],
        validators=[Optional()],
    )
    latitude = FloatField(
        "Latitude",
        validators=[InputRequired(), NumberRange(min=-90, max=90)],
    )
    longitude = FloatField(
        "Longitude",
        validators=[InputRequired(), NumberRange(min=-180, max=180)],
    )
    image = FileField(
        "Photograph (optional, max 5 MB)",
        validators=[
            Optional(),
            FileAllowed(["jpg", "jpeg", "png", "webp"], "Only JPG, PNG or WEBP images are allowed."),
        ],
    )
    submit = SubmitField("Submit report")


class StatusForm(FlaskForm):
    status = SelectField(
        "Report status",
        choices=[(s, s) for s in STATUS_CHOICES],
        validators=[DataRequired()],
    )
    submit = SubmitField("Update status")
