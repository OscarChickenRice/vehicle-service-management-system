from datetime import date, datetime, time

import flet as ft


def format_date_for_api(value, *, optional=False):
    """Return a stable YYYY-MM-DD value for the existing Flask API contract."""
    value = (value or "").strip()
    if not value:
        if optional:
            return None
        raise ValueError("Choose a date.")
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as error:
        raise ValueError("Choose a valid date from the calendar.") from error


def date_picker_field(page, label, value="", *, prevent_past=False, optional=False):
    """Build a read-only date field that opens Flet's native calendar dialog."""
    selected_value = (value or "").strip()
    field = ft.TextField(
        label=label,
        value=selected_value,
        hint_text="Select a date (YYYY-MM-DD)" if optional else "Choose a date (YYYY-MM-DD)",
        read_only=True,
    )

    def open_picker(_):
        today = date.today()
        first_day = today if prevent_past else date(1900, 1, 1)
        try:
            selected_day = date.fromisoformat((field.value or "").strip())
        except ValueError:
            selected_day = today
        if selected_day < first_day:
            selected_day = first_day

        def selected(event):
            chosen = event.control.value
            if chosen is not None:
                field.value = chosen.date().isoformat()
                page.update()

        picker = ft.DatePicker(
            first_date=datetime.combine(first_day, time.min),
            last_date=datetime(2100, 12, 31),
            current_date=datetime.combine(today, time.min),
            value=datetime.combine(selected_day, time.min),
            entry_mode=ft.DatePickerEntryMode.CALENDAR,
            help_text=label,
            on_change=selected,
        )
        page.show_dialog(picker)

    field.on_click = open_picker
    suffix_controls = [
        ft.IconButton(
            icon=ft.Icons.CALENDAR_MONTH,
            tooltip="Choose date",
            on_click=open_picker,
        ),
    ]
    if optional:
        suffix_controls.append(ft.IconButton(
            icon=ft.Icons.CLEAR,
            tooltip="Clear date",
            on_click=lambda _: clear_date(),
        ))
    field.suffix = ft.Row(controls=suffix_controls, spacing=0, tight=True)

    def clear_date():
        field.value = ""
        page.update()

    return field
