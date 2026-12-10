import json
import os
from pathlib import Path
from urllib.parse import quote_plus
import flet as ft
from dotenv import load_dotenv
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from detail_card import detail_sections, vehicle_detail_sections


load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DEFAULT_API = os.getenv(
    "WORKSHOP_API_URL",
    "http://127.0.0.1:5000/api"
).rstrip("/")

API = DEFAULT_API


def set_api_base_url(url):
    global API
    API = url.strip().rstrip("/")


def get_api_base_url():
    return API

FORMS = {
    "customers": ("Customer", "Customer_ID", {
        "Cus_Name": "Full name", "Phone": "Phone", "Email": "Email (required)",
        "Street_Address": "Street address", "Zip_Code": "Postcode",
    }),
    "vehicles": ("Vehicle", "Vehicle_ID", {
        "License_Plate": "Registration plate", "VIN": "VIN (optional)", "Make": "Vehicle Brand",
        "Model": "Model", "Year": "Year", "Color": "Colour (optional)",
    }),
}


def call_api(path, method="GET", payload=None, *, token=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"{API}/{path}", data=data, method=method, headers=headers)
    try:
        with urlopen(request, timeout=10) as response:
            return None if response.status == 204 else json.load(response)
    except HTTPError as error:
        try:
            message = json.load(error).get("error", f"Request failed ({error.code}).")
        except (ValueError, AttributeError):
            message = f"Request failed ({error.code})."
        raise RuntimeError(message) from error
    except (URLError, TimeoutError) as error:
        raise RuntimeError("Could not reach the Flask API. Check that the Flask backend is running.") from error




def record_controls(page, resource, heading, surface, glass_button, render, api, record=None, editing=False, profile_id=None, query=""):
    label, key, labels = FORMS[resource]
    notice = ft.Text(color="#D79383")

    def report(error):
        notice.value = str(error)
        page.update()

    def show_list(message="", search_query=""):
        render(record_controls(
            page, resource, heading, surface, glass_button, render, api,
            profile_id=profile_id, query=search_query,
        ))
        if message:
            page.show_dialog(ft.SnackBar(content=ft.Text(message)))

    def show_form(item=None):
        render(record_controls(page, resource, heading, surface, glass_button, render, api, item, editing=True, profile_id=profile_id))

    if not editing:
        controls = [
            heading(f"{label} Management"),
            *([] if profile_id else [glass_button(f"Add {label}", ft.Icons.ADD, lambda _: show_form())]),
            ft.TextButton("Refresh", on_click=lambda _: show_list(search_query=query)),
            notice,
        ]
        if profile_id is None:
            search = ft.TextField(
                label=f"Search {label.lower()}",
                hint_text="Name, phone, plate, VIN, or model",
                value=query,
                prefix_icon=ft.Icons.SEARCH,
                expand=True,
            )
            search.on_submit = lambda _: show_list(search_query=search.value or "")
            controls.insert(1, ft.Row([
                search,
                ft.IconButton(
                    icon=ft.Icons.SEARCH, tooltip="Search",
                    on_click=lambda _: show_list(search_query=search.value or ""),
                ),
            ]))
        try:
            path = f"{resource}?q={quote_plus(query)}" if query and profile_id is None else resource
            rows = [api(f"customers/{profile_id}")] if profile_id else api(path)
            owners = {}
            if resource == "vehicles" and rows:
                owners = {item["Customer_ID"]: item["Cus_Name"] for item in api("customers")}
        except RuntimeError as error:
            notice.value = str(error)
            return controls
        if not rows:
            controls.append(surface(ft.Text(f"No {resource} registered yet.", color="#A9B0B4")))
        for row in rows:
            edit_button = ft.TextButton("Edit", icon=ft.Icons.EDIT, on_click=lambda _, item=row: show_form(item))
            if resource == "vehicles":
                owner_name = owners.get(row["Customer_ID"], f"#{row['Customer_ID']}")
                sections = vehicle_detail_sections(row, owner_name=owner_name)
                controls.append(surface(detail_sections(sections, footer=edit_button)))
            else:
                sections = [
                    (
                        "Customer Profile",
                        "#84CC16",
                        [
                            ("Name", row.get("Cus_Name"), "#4ADE80"),
                            ("Phone", row.get("Phone"), "#60A5FA"),
                        ],
                    ),
                    (
                        "Contact & Address",
                        "#2DD4BF",
                        [
                            ("Email", row.get("Email"), "#F3F4F6"),
                            ("Address", row.get("Street_Address"), "#F3F4F6"),
                            ("Postcode", row.get("Zip_Code"), "#F59E0B"),
                        ],
                    ),
                ]
                controls.append(surface(detail_sections(sections, footer=edit_button)))
        return controls

    existing = record is not None
    record = record or {}
    fields = {
        field: ft.TextField(label=caption, value=str(record.get(field) or ""))
        for field, caption in labels.items()
    }
    back = ft.TextButton(f"Back to {resource}", on_click=lambda _: show_list())
    title = heading(f"{'Edit' if existing else 'Add'} {label}")
    if resource == "vehicles":
        try:
            owners = api("customers")
        except RuntimeError as error:
            return [title, surface(ft.Text(str(error))), back]
        if not owners:
            return [title, surface(ft.Text("Add a customer before registering a vehicle.")), back]
        fields["Customer_ID"] = ft.Dropdown(
            label="Owner",
            value=str(record["Customer_ID"]) if existing else None,
            options=[
                ft.DropdownOption(key=str(owner["Customer_ID"]),
                                  text=f"{owner['Cus_Name']} (#{owner['Customer_ID']})")
                for owner in owners
            ],
        )
    path = f"{resource}/{record[key]}" if existing else resource

    def save(_):
        try:
            api(path, "PUT" if existing else "POST", {
                field: control.value for field, control in fields.items()
            })
        except RuntimeError as error:
            report(error)
            return
        show_list(f"{label} saved.")

    def delete(_):
        page.pop_dialog()
        try:
            api(path, "DELETE")
        except RuntimeError as error:
            report(error)
            return
        show_list(f"{label} deleted.")

    def confirm_delete(_):
        page.show_dialog(ft.AlertDialog(
            title=ft.Text(f"Delete this {label.lower()}?"),
            content=ft.Text("This permanently removes the record."),
            actions=[
                ft.TextButton("Keep", on_click=lambda _: page.pop_dialog()),
                ft.TextButton("Delete", on_click=delete),
            ],
        ))

    actions = [glass_button("Save Changes" if existing else f"Save {label}", ft.Icons.SAVE, save), back]
    if existing and not profile_id:
        actions.append(ft.TextButton("Delete Record", icon=ft.Icons.DELETE, on_click=confirm_delete))
    return [title, surface(ft.Column([*fields.values(), notice, *actions], spacing=12))]


