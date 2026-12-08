import flet as ft


def account_controls(page, heading, surface, button, render, api, is_superadmin):
    notice = ft.Text(color="#D79383")

    def refresh():
        render(account_controls(page, heading, surface, button, render, api, is_superadmin))

    def form(account=None):
        note = ft.Text(color="#D79383")
        username = ft.TextField(label="Username")
        password = ft.TextField(
            label="Temporary Password" if account is None else "New Password (optional)",
            password=True, can_reveal_password=True,
        )
        active = ft.Switch(label="Account enabled", value=bool(account["Active"]) if account else True)

        def save(_):
            try:
                if account is None:
                    api("accounts", "POST", {
                        "username": (username.value or "").strip(), "password": password.value,
                    })
                else:
                    api(f"accounts/{account['Account_ID']}", "PUT", {
                        "active": active.value, "password": password.value,
                    })
            except RuntimeError as error:
                note.value = str(error)
                page.update()
                return
            refresh()

        if account is None:
            fields = [username, password]
            title = "Create Administrator"
        else:
            fields = [ft.Text(f"{account['Username']} · {account['Role']}"), active, password]
            title = "Manage Account"
        render([heading(title), surface(ft.Column([
            *fields, note, button("Save Account", ft.Icons.SAVE, save),
            ft.TextButton("Back to Accounts", on_click=lambda _: refresh()),
        ], spacing=12))])

    controls = [
        heading("Account Management"),
        *([button("Create Administrator", ft.Icons.PERSON_ADD, lambda _: form())] if is_superadmin else []),
        notice,
    ]
    try:
        accounts = api("accounts")
    except RuntimeError as error:
        notice.value = str(error)
        return controls

    for account in accounts:
        role = {"admin": "Administrator", "superadmin": "Superadmin", "customer": "Customer"}[account["Role"]]
        status = "Enabled" if account["Active"] else "Disabled"
        details = f"{role} · {status}"
        if account["Cus_Name"]:
            details += f" · {account['Cus_Name']}"
        controls.append(surface(ft.Column([
            ft.Text(account["Username"], size=18, weight=ft.FontWeight.BOLD),
            ft.Text(details, color="#A9B0B4"),
            ft.TextButton("Manage", icon=ft.Icons.MANAGE_ACCOUNTS, on_click=lambda _, item=account: form(item)),
        ], spacing=7)))
    return controls

