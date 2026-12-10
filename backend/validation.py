from datetime import date
import re


def text(data, key, label, limit, pattern=None, optional=False):
    value = data.get(key, "")
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{label} must be text.")
    value = value.strip()
    if not value and optional:
        return None
    if not value or len(value) > limit or (pattern and not re.fullmatch(pattern, value)):
        raise ValueError(f"Enter a valid {label.lower()} (up to {limit} characters).")
    return value


def customer_values(data):
    if not str(data.get("Email") or "").strip():
        raise ValueError("Email address is required.")
    return (
        text(data, "Cus_Name", "Name", 100, r"[^\W\d_]+(?:[ '\u2019-][^\W\d_]+)*"),
        text(data, "Phone", "Phone number", 15, r"\+?[0-9]+(?:[ -][0-9]+)*"),
        text(data, "Email", "Email address", 100, r"[^\s@]+@[^\s@]+\.[^\s@]+"),
        text(data, "Street_Address", "Street address", 255),
        text(data, "Zip_Code", "Postcode", 5, r"[0-9]{5}"),
    )


def vehicle_values(data):
    year = str(data.get("Year", "")).strip()
    if not re.fullmatch(r"[0-9]{4}", year) or not 1900 <= int(year) <= date.today().year + 1:
        raise ValueError(f"Enter a year from 1900 to {date.today().year + 1}.")
    owner = str(data.get("Customer_ID", ""))
    if not re.fullmatch(r"[0-9]{1,10}", owner) or not 0 < int(owner) <= 4294967295:
        raise ValueError("Select a customer as the vehicle owner.")
    vin = text(data, "VIN", "17-character VIN", 17, r"[A-HJ-NPR-Z0-9]{17}", optional=True)
    return (
        text(data, "License_Plate", "Registration plate", 15, r"[A-Za-z0-9]+").upper(),
        vin.upper() if vin is not None else None,
        text(data, "Make", "Vehicle Brand", 50),
        text(data, "Model", "Model", 50),
        int(year),
        text(data, "Color", "Colour", 30, r"[^\W\d_]+(?:[ -][^\W\d_]+)*", optional=True),
        int(owner),
    )



def spare_part_values(data):
    """Validate inventory fields and return values in database column order."""
    from decimal import Decimal, InvalidOperation

    name = text(data, "part_name", "Part name", 100)

    def whole_number(key, label):
        raw = data.get(key)
        if isinstance(raw, bool):
            raise ValueError(f"{label} must be a whole number.")
        value = str(raw if raw is not None else "").strip()
        if not re.fullmatch(r"[0-9]{1,9}", value):
            raise ValueError(f"{label} must be a non-negative whole number.")
        return int(value)

    quantity = whole_number("quantity", "Quantity")
    minimum = whole_number("minimum_stock", "Minimum stock")
    try:
        price = Decimal(str(data.get("unit_price", "0")).strip())
    except (InvalidOperation, ValueError):
        raise ValueError("Unit price must be a valid amount.") from None
    if not price.is_finite() or price < 0 or price > Decimal("99999999.99"):
        raise ValueError("Unit price must be between 0 and 99,999,999.99.")
    if price.as_tuple().exponent < -2:
        raise ValueError("Unit price can have at most 2 decimal places.")
    return name, quantity, minimum, price
