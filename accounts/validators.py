from django.core.validators import RegexValidator

# Shared input rules for every form that takes contact or delivery details.
phone_validator = RegexValidator(
    r"^[6-9][0-9]{9}$",
    "Enter a 10-digit mobile number using numbers only, e.g. 9876543210.",
)
pin_validator = RegexValidator(r"^[1-9][0-9]{5}$", "Enter a 6-digit PIN code using numbers only.")
name_validator = RegexValidator(
    r"^[A-Za-z][A-Za-z .'-]*$",
    "Use letters and spaces only.",
)

# Browser-side hints that match the rules above. data-digits is the digit limit app.js
# applies after stripping non-digits, so a pasted "98765 43210" keeps all ten digits.
PHONE_ATTRS = {
    "inputmode": "numeric", "pattern": "[6-9][0-9]{9}",
    "placeholder": "9876543210", "autocomplete": "tel-national", "data-digits": "10",
    "title": "10-digit mobile number, numbers only",
}
PIN_ATTRS = {
    "inputmode": "numeric", "pattern": "[1-9][0-9]{5}",
    "placeholder": "700001", "autocomplete": "postal-code", "data-digits": "6",
    "title": "6-digit PIN code, numbers only",
}
# Any valid email is accepted (Gmail, Outlook, Yahoo, work addresses, ...).
# The browser's type="email" check and Django's EmailField do the validation.
EMAIL_ATTRS = {
    "placeholder": "you@example.com", "autocomplete": "email",
    "title": "Enter a valid email address",
}
NAME_ATTRS = {"placeholder": "Your name", "autocomplete": "name"}
