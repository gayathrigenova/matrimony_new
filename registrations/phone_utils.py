import re

from .models import Registration


DUPLICATE_PHONE_MESSAGE = (
    "This mobile number is already registered. Please use another number."
)


def normalize_phone_number(phone, phone_country_code="+91"):
    value = str(phone or "").strip()
    digits = re.sub(r"\D", "", value)
    country_digits = re.sub(r"\D", "", str(phone_country_code or "+91"))
    if not digits:
        return ""

    if country_digits and value.startswith("+") and digits.startswith(country_digits):
        digits = digits[len(country_digits):]
    elif (
        country_digits
        and value.startswith("00")
        and digits.startswith(f"00{country_digits}")
    ):
        digits = digits[len(country_digits) + 2:]
    elif country_digits == "91" and len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]

    if country_digits == "91" and len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits


def registration_phone_exists(phone, phone_country_code="+91", exclude_registration_id=None):
    national_number = normalize_phone_number(phone, phone_country_code)
    if not national_number:
        return False

    country_digits = re.sub(r"\D", "", str(phone_country_code or "+91"))
    possible_values = {
        national_number,
        f"{country_digits}{national_number}",
        f"+{country_digits}{national_number}",
    }
    registrations = Registration.objects.filter(phone__in=possible_values)
    if exclude_registration_id is not None:
        registrations = registrations.exclude(pk=exclude_registration_id)
    return registrations.exists()
