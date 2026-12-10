import flet as ft


def detail_row(label: str, value, value_color: str = "#F3F4F6") -> ft.Row:
    """Build a two-column label/value row matching the sectioned dark detail card."""
    text = "--" if value is None or str(value).strip() == "" else str(value)
    return ft.Row(
        [
            ft.Text(label, size=14, color="#9CA3AF", expand=True),
            ft.Text(
                text,
                size=14,
                weight=ft.FontWeight.W_600,
                color=value_color,
                text_align=ft.TextAlign.RIGHT,
            ),
        ],
        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=12,
    )


def detail_sections(sections, footer: ft.Control | None = None) -> ft.Column:
    """Arrange colored-heading key-value sections separated by thin dark dividers."""
    blocks = []
    for section in sections:
        title, title_color, rows = section[:3]
        notes = section[3] if len(section) > 3 else ()
        section_controls = [
            ft.Text(
                title.upper(),
                size=11,
                weight=ft.FontWeight.W_700,
                color=title_color,
                style=ft.TextStyle(letter_spacing=1.1),
            ),
            *[
                detail_row(row[0], row[1], row[2] if len(row) > 2 else "#F3F4F6")
                for row in rows
            ],
        ]
        for note in notes:
            section_controls.append(
                note if isinstance(note, ft.Control) else ft.Text(str(note), size=13, color="#D1D5DB")
            )
        if blocks:
            blocks.append(ft.Divider(height=1, color="#23262F"))
        blocks.append(ft.Column(section_controls, spacing=7))

    if footer is not None:
        if blocks:
            blocks.append(ft.Divider(height=1, color="#23262F"))
        blocks.append(footer)

    return ft.Column(blocks, spacing=12)


def vehicle_detail_sections(vehicle: dict, owner_name: str | None = None):
    """Build standardized sections for vehicle status and details."""
    sections = [
        (
            "Vehicle Status & Identity",
            "#84CC16",
            [
                ("Registration Plate", vehicle.get("License_Plate"), "#4ADE80"),
                (f"{vehicle.get('Make') or ''} {vehicle.get('Model') or ''}".strip() or "Model", vehicle.get("Year"), "#60A5FA"),
            ],
        ),
        (
            "Specifications",
            "#2DD4BF",
            [
                ("VIN", vehicle.get("VIN"), "#F3F4F6"),
                ("Colour", vehicle.get("Color"), "#F59E0B"),
            ],
        ),
    ]
    if owner_name is not None:
        sections.append((
            "Owner",
            "#FB923C",
            [("Customer", owner_name, "#F3F4F6")],
        ))
    return sections
