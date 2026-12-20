from __future__ import annotations

import sqlite3
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from auth import (
    Account,
    AuthenticationError,
    PasswordPolicyError,
    SetupAlreadyComplete,
    authenticate,
    change_password,
    create_supervisor_account,
    create_subshop_account,
    recover_supervisor_account,
    reset_subshop_password,
    setup_supervisor,
)
from base import initialize_database, open_database


class GestionLocationApp:
    def __init__(self, root: tk.Tk, connection: sqlite3.Connection) -> None:
        self.root = root
        self.connection = connection
        self.account: Account | None = None
        self.inactivity_job: str | None = None
        self.root.title("Gestion Location")
        self.root.geometry("1280x760")
        self.root.minsize(980, 620)
        self.root.configure(bg="#f4f6fb")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind_all("<KeyPress>", self.reset_inactivity_timer)
        self.root.bind_all("<ButtonPress>", self.reset_inactivity_timer)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#f4f6fb")
        style.configure("TLabel", background="#f4f6fb", foreground="#172033")
        style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"))
        style.configure("Subtitle.TLabel", foreground="#526078")
        style.configure("TButton", padding=(12, 8))
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"))

        if not self.has_supervisor():
            self.show_setup()
            return
        self.show_login()

    def has_supervisor(self) -> bool:
        return self.connection.execute(
            "SELECT 1 FROM users WHERE role = 'supervisor' LIMIT 1"
        ).fetchone() is not None

    def clear_window(self, padding: int = 36) -> ttk.Frame:
        if self.inactivity_job is not None:
            self.root.after_cancel(self.inactivity_job)
            self.inactivity_job = None
        for child in self.root.winfo_children():
            child.destroy()

        outer = ttk.Frame(self.root, padding=padding)
        outer.pack(fill="both", expand=True)
        return outer

    def show_setup(self) -> bool:
        self.root.title("Gestion Location - Initial setup")
        frame = self.clear_window()
        ttk.Label(frame, text="Welcome", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            frame,
            text="Create the supervisor account to get started.",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(4, 20))

        username = self.add_entry(frame, "Username")
        password = self.add_entry(frame, "Password", secret=True)
        confirm = self.add_entry(frame, "Confirm password", secret=True)

        def create_account() -> None:
            if password.get() != confirm.get():
                messagebox.showwarning(
                    "Passwords do not match", "Enter the same password twice.", parent=self.root
                )
                return
            try:
                _, recovery_code = setup_supervisor(
                    self.connection, username.get(), password.get()
                )
            except (ValueError, SetupAlreadyComplete, sqlite3.IntegrityError) as error:
                messagebox.showwarning("Could not create account", str(error), parent=self.root)
                return
            messagebox.showinfo(
                "Save your recovery code",
                "Keep this recovery code somewhere safe. It is shown only once:\n\n"
                f"{recovery_code}",
                parent=self.root,
            )
            self.show_login()

        ttk.Button(
            frame, text="Create supervisor account", command=create_account, style="Primary.TButton"
        ).pack(anchor="e", pady=(18, 0))
        return True

    def show_login(self) -> None:
        self.root.title("Gestion Location - Sign in")
        frame = self.clear_window()
        ttk.Label(frame, text="Gestion Location", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            frame, text="Sign in to your local rental shop workspace.", style="Subtitle.TLabel"
        ).pack(anchor="w", pady=(4, 20))

        username = self.add_entry(frame, "Username")
        password = self.add_entry(frame, "Password", secret=True)

        def sign_in() -> None:
            try:
                account = authenticate(self.connection, username.get(), password.get())
            except AuthenticationError as error:
                messagebox.showwarning("Sign-in failed", str(error), parent=self.root)
                return

            if account.must_change_password and not self.change_password_dialog(account):
                return
            self.account = account
            self.show_dashboard()

        actions = ttk.Frame(frame)
        actions.pack(fill="x", pady=(18, 0))
        ttk.Button(actions, text="Recover account", command=self.recover_dialog).pack(side="left")
        ttk.Button(actions, text="Sign in", command=sign_in, style="Primary.TButton").pack(
            side="right"
        )
        password.bind("<Return>", lambda _event: sign_in())
        username.focus_set()

    def show_dashboard(self) -> None:
        if self.account is None:
            self.show_login()
            return

        self.root.title("Gestion Location")
        frame = self.clear_window(padding=0)
        if self.account.role == "supervisor":
            self.show_supervisor_dashboard(frame)
        else:
            self.show_subshop_workspace(frame, "Tableau de bord")
        self.reset_inactivity_timer()

    def show_subshop_workspace(self, outer: ttk.Frame, page: str) -> None:
        if self.account is None or self.account.shop_id is None:
            self.show_login()
            return

        background = "#f4f7fb"
        navy = "#14243b"
        blue = "#2866b2"
        white = "#ffffff"
        text = "#1c2738"
        muted = "#65738a"
        shop = self.connection.execute(
            "SELECT name FROM shops WHERE id = ?", (self.account.shop_id,)
        ).fetchone()
        shop_name = shop["name"] if shop else self.account.username

        sidebar = tk.Frame(outer, bg=navy, width=220)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Label(
            sidebar,
            text="Gestion Location",
            bg=navy,
            fg=white,
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w", padx=24, pady=(28, 32))
        for label in ("Tableau de bord", "Locations", "Stock", "Déclaration"):
            selected = page == label
            tk.Button(
                sidebar,
                text=label,
                command=(
                    lambda selected_page=label: self.show_subshop_workspace(
                        self.clear_window(padding=0), selected_page
                    )
                    if selected_page in ("Tableau de bord", "Stock")
                    else self.show_coming_soon(selected_page)
                ),
                bg=blue if selected else navy,
                fg=white if selected else "#d2dbea",
                activebackground=blue if selected else "#203754",
                activeforeground=white,
                relief="flat",
                bd=0,
                anchor="w",
                padx=14,
                font=("Segoe UI", 10, "bold" if selected else "normal"),
                cursor="hand2",
            ).pack(fill="x", padx=16, pady=4, ipady=8)

        tk.Frame(sidebar, bg=navy).pack(fill="both", expand=True)
        tk.Label(
            sidebar,
            text=shop_name,
            bg=navy,
            fg="#d2dbea",
            font=("Segoe UI", 10),
        ).pack(anchor="w", padx=24, pady=(0, 8))
        tk.Button(
            sidebar,
            text="Se déconnecter",
            command=self.show_login,
            bg=navy,
            fg="#d2dbea",
            activebackground="#203754",
            activeforeground=white,
            relief="flat",
            bd=0,
            anchor="w",
            padx=8,
            font=("Segoe UI", 10),
            cursor="hand2",
        ).pack(fill="x", padx=16, pady=(0, 5))

        main = tk.Frame(outer, bg=background)
        main.pack(side="left", fill="both", expand=True)
        content = tk.Frame(main, bg=background)
        content.pack(fill="both", expand=True, padx=38, pady=30)
        if page == "Tableau de bord":
            self.show_subshop_dashboard(content, shop_name)
        elif page == "Ajouter un vêtement":
            self.show_garment_form(content)
        else:
            self.show_garment_list(content)
        self.reset_inactivity_timer()

    def get_subshop_dashboard_data(self, shop_id: int) -> dict[str, object]:
        summary = self.connection.execute(
            """
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN state = 'Disponible' THEN 1 ELSE 0 END) AS available,
                   SUM(CASE WHEN state = 'En location' THEN 1 ELSE 0 END) AS rented,
                   SUM(CASE WHEN state = 'À nettoyer' THEN 1 ELSE 0 END) AS cleaning,
                   SUM(CASE WHEN state = 'Indisponible' THEN 1 ELSE 0 END) AS unavailable
            FROM garments
            WHERE shop_id = ?
            """,
            (shop_id,),
        ).fetchone()
        recent_garments = self.connection.execute(
            """
            SELECT garment_code, model, category, state, created_at
            FROM garments
            WHERE shop_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 5
            """,
            (shop_id,),
        ).fetchall()
        return {
            "total": summary["total"] or 0,
            "available": summary["available"] or 0,
            "rented": summary["rented"] or 0,
            "cleaning": summary["cleaning"] or 0,
            "unavailable": summary["unavailable"] or 0,
            "recent_garments": recent_garments,
        }

    def show_subshop_dashboard(self, content: tk.Frame, shop_name: str) -> None:
        if self.account is None or self.account.shop_id is None:
            return
        background = "#f4f7fb"
        white = "#ffffff"
        text = "#1c2738"
        muted = "#65738a"
        blue = "#2866b2"
        data = self.get_subshop_dashboard_data(self.account.shop_id)

        tk.Label(
            content,
            text=f"Bonjour, {shop_name}",
            bg=background,
            fg=text,
            font=("Segoe UI", 24, "bold"),
        ).pack(anchor="w")
        tk.Label(
            content,
            text="Voici un aperçu de l’activité de votre magasin.",
            bg=background,
            fg=muted,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(4, 20))

        metrics = tk.Frame(content, bg=background)
        metrics.pack(fill="x", pady=(0, 20))
        for column in range(4):
            metrics.grid_columnconfigure(column, weight=1, uniform="shop_metrics")
        self.add_metric_card(metrics, 0, "Articles en stock", str(data["total"]))
        self.add_metric_card(metrics, 1, "Disponibles", str(data["available"]))
        self.add_metric_card(metrics, 2, "En location", str(data["rented"]))
        self.add_metric_card(metrics, 3, "À nettoyer", str(data["cleaning"]))

        body = tk.Frame(content, bg=background)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=3, uniform="dashboard_body")
        body.grid_columnconfigure(1, weight=2, uniform="dashboard_body")
        body.grid_rowconfigure(0, weight=1)

        recent_card = tk.Frame(
            body,
            bg=white,
            highlightbackground="#dce4ef",
            highlightthickness=1,
        )
        recent_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        tk.Label(
            recent_card,
            text="Articles ajoutés récemment",
            bg=white,
            fg=text,
            font=("Segoe UI", 14, "bold"),
            anchor="w",
        ).pack(fill="x", padx=20, pady=(18, 12))
        garments = data["recent_garments"]
        if not garments:
            tk.Label(
                recent_card,
                text="Votre stock est encore vide.\nAjoutez un vêtement pour commencer.",
                bg=white,
                fg=muted,
                font=("Segoe UI", 10),
                justify="left",
                anchor="w",
            ).pack(fill="x", padx=20, pady=(8, 20))
        else:
            for garment in garments:
                row = tk.Frame(recent_card, bg=white)
                row.pack(fill="x", padx=20, pady=7)
                tk.Label(
                    row,
                    text=f"{garment['garment_code']}  ·  {garment['model']}",
                    bg=white,
                    fg=text,
                    font=("Segoe UI", 10, "bold"),
                    anchor="w",
                ).pack(side="left", fill="x", expand=True)
                tk.Label(
                    row,
                    text=garment["state"],
                    bg="#e8f3ec" if garment["state"] == "Disponible" else "#edf1f6",
                    fg="#18764e" if garment["state"] == "Disponible" else muted,
                    font=("Segoe UI", 9, "bold"),
                    padx=8,
                    pady=4,
                ).pack(side="right")
                tk.Label(
                    recent_card,
                    text=f"{garment['category']}  ·  {garment['created_at'][:10]}",
                    bg=white,
                    fg=muted,
                    font=("Segoe UI", 9),
                    anchor="w",
                ).pack(fill="x", padx=20, pady=(0, 5))

        actions_card = tk.Frame(
            body,
            bg=white,
            highlightbackground="#dce4ef",
            highlightthickness=1,
        )
        actions_card.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        tk.Label(
            actions_card,
            text="Actions rapides",
            bg=white,
            fg=text,
            font=("Segoe UI", 14, "bold"),
            anchor="w",
        ).pack(fill="x", padx=20, pady=(18, 14))
        for label, command, primary in (
            (
                "+ Ajouter un vêtement",
                lambda: self.show_subshop_workspace(
                    self.clear_window(padding=0), "Ajouter un vêtement"
                ),
                True,
            ),
            (
                "Consulter le stock",
                lambda: self.show_subshop_workspace(
                    self.clear_window(padding=0), "Stock"
                ),
                False,
            ),
            (
                "Créer une location",
                lambda: self.show_coming_soon("Locations"),
                False,
            ),
        ):
            tk.Button(
                actions_card,
                text=label,
                command=command,
                bg=blue if primary else white,
                fg=white if primary else blue,
                activebackground="#1e5597" if primary else "#edf4fc",
                activeforeground=white if primary else blue,
                relief="flat" if primary else "solid",
                bd=0 if primary else 1,
                anchor="w",
                padx=14,
                pady=11,
                font=("Segoe UI", 10, "bold"),
                cursor="hand2",
            ).pack(fill="x", padx=20, pady=5)

        tk.Label(
            actions_card,
            text="Locations et recettes seront affichées ici lorsque leur gestion sera disponible.",
            bg=white,
            fg=muted,
            font=("Segoe UI", 9),
            wraplength=250,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=20, pady=(15, 20))

    def show_garment_list(self, content: tk.Frame) -> None:
        if self.account is None or self.account.shop_id is None:
            return
        background = "#f4f7fb"
        white = "#ffffff"
        text = "#1c2738"
        muted = "#65738a"
        blue = "#2866b2"
        tk.Label(
            content,
            text="Stock",
            bg=background,
            fg=text,
            font=("Segoe UI", 24, "bold"),
        ).pack(anchor="w")
        tk.Label(
            content,
            text="Consultez les vêtements enregistrés dans votre magasin.",
            bg=background,
            fg=muted,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(4, 20))
        header = tk.Frame(content, bg=background)
        header.pack(fill="x", pady=(0, 14))
        tk.Label(
            header,
            text="Vêtements",
            bg=background,
            fg=text,
            font=("Segoe UI", 15, "bold"),
        ).pack(side="left")
        tk.Button(
            header,
            text="+ Ajouter un vêtement",
            command=lambda: self.show_subshop_workspace(
                self.clear_window(padding=0), "Ajouter un vêtement"
            ),
            bg=blue,
            fg=white,
            activebackground="#1e5597",
            activeforeground=white,
            relief="flat",
            bd=0,
            padx=18,
            pady=11,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        ).pack(side="right")

        card = tk.Frame(
            content,
            bg=white,
            highlightbackground="#dce4ef",
            highlightthickness=1,
        )
        card.pack(fill="both", expand=True)
        table = tk.Frame(card, bg=white)
        table.pack(fill="both", expand=True, padx=16, pady=14)
        columns = (
            ("Matricule", 1),
            ("Modèle", 2),
            ("Catégorie", 1),
            ("Couleur", 1),
            ("Taille", 1),
            ("État", 1),
            ("Prix / jour", 1),
            ("Caution", 1),
        )
        for index, (heading, weight) in enumerate(columns):
            table.grid_columnconfigure(index, weight=weight, uniform="garments")
            tk.Label(
                table,
                text=heading,
                bg=white,
                fg=muted,
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ).grid(row=0, column=index, sticky="ew", padx=8, pady=(8, 10))
        garments = self.connection.execute(
            """
            SELECT garment_code, model, category, color, size, state,
                   daily_price, deposit
            FROM garments
            WHERE shop_id = ?
            ORDER BY garment_code COLLATE NOCASE
            """,
            (self.account.shop_id,),
        ).fetchall()
        if not garments:
            tk.Label(
                table,
                text="Aucun vêtement enregistré. Ajoutez votre premier article.",
                bg=white,
                fg=muted,
                font=("Segoe UI", 10),
                anchor="w",
            ).grid(row=1, column=0, columnspan=len(columns), sticky="ew", padx=8, pady=22)
            return
        for row_index, garment in enumerate(garments, start=1):
            for column_index, value in enumerate(garment):
                display = (
                    f"{value:,}".replace(",", " ")
                    if column_index in (6, 7)
                    else str(value)
                )
                tk.Label(
                    table,
                    text=display,
                    bg=white,
                    fg=text,
                    font=("Segoe UI", 9),
                    anchor="w",
                ).grid(
                    row=row_index,
                    column=column_index,
                    sticky="ew",
                    padx=8,
                    pady=12,
                )

    def show_garment_form(self, content: tk.Frame) -> None:
        if self.account is None or self.account.shop_id is None:
            return
        background = "#f4f7fb"
        white = "#ffffff"
        text = "#1c2738"
        muted = "#65738a"
        blue = "#2866b2"
        tk.Label(
            content,
            text="Stock › Ajouter un vêtement",
            bg=background,
            fg=muted,
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(0, 6))
        tk.Label(
            content,
            text="Ajouter un vêtement",
            bg=background,
            fg=text,
            font=("Segoe UI", 24, "bold"),
        ).pack(anchor="w", pady=(0, 18))

        card = tk.Frame(
            content,
            bg=white,
            highlightbackground="#dce4ef",
            highlightthickness=1,
        )
        card.pack(fill="x")
        fields = tk.Frame(card, bg=white)
        fields.pack(fill="x", padx=20, pady=16)
        fields.grid_columnconfigure(0, weight=1, uniform="garment_fields")
        fields.grid_columnconfigure(1, weight=1, uniform="garment_fields")
        entries: dict[str, tk.Entry] = {}
        field_specs = (
            ("Matricule", "code", "R-060"),
            ("Modèle", "model", "Robe de soirée"),
            ("Catégorie", "category", "Robe"),
            ("Couleur", "color", "Rouge"),
            ("Taille", "size", "38"),
            ("État", "state", "Disponible"),
            ("Prix de location par jour (DA)", "daily_price", "3000"),
            ("Caution (DA)", "deposit", "5000"),
        )
        for index, (label, key, placeholder) in enumerate(field_specs):
            row, column = divmod(index, 2)
            wrapper = tk.Frame(fields, bg=white)
            wrapper.grid(
                row=row,
                column=column,
                sticky="ew",
                padx=(0, 16) if column == 0 else (0, 0),
                pady=(4, 10),
            )
            tk.Label(
                wrapper,
                text=label,
                bg=white,
                fg=muted,
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ).pack(fill="x", pady=(0, 5))
            if key == "state":
                value = tk.StringVar(value=placeholder)
                selector = ttk.Combobox(
                    wrapper,
                    textvariable=value,
                    values=("Disponible", "En location", "À nettoyer", "Indisponible"),
                    state="readonly",
                    font=("Segoe UI", 10),
                )
                selector.pack(fill="x", ipady=5)
                entries[key] = selector
            else:
                entry = tk.Entry(
                    wrapper,
                    font=("Segoe UI", 10),
                    relief="solid",
                    bd=1,
                    highlightthickness=0,
                )
                entry.insert(0, placeholder)
                entry.pack(fill="x", ipady=8, padx=1)
                entries[key] = entry
        tk.Label(
            card,
            text="Le matricule doit être unique dans votre magasin.",
            bg=white,
            fg=muted,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 18))

        buttons = tk.Frame(content, bg=background)
        buttons.pack(anchor="w", pady=(18, 0))
        tk.Button(
            buttons,
            text="Enregistrer",
            command=lambda: self.save_garment(entries),
            bg=blue,
            fg=white,
            activebackground="#1e5597",
            activeforeground=white,
            relief="flat",
            bd=0,
            padx=19,
            pady=11,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        ).pack(side="left", padx=(0, 14))
        tk.Button(
            buttons,
            text="Annuler",
            command=lambda: self.show_subshop_workspace(
                self.clear_window(padding=0), "Stock"
            ),
            bg=white,
            fg=blue,
            activebackground="#edf4fc",
            activeforeground=blue,
            relief="solid",
            bd=1,
            padx=19,
            pady=10,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        ).pack(side="left")

    def save_garment(self, entries: dict[str, tk.Entry]) -> None:
        if self.account is None or self.account.shop_id is None:
            return
        values = {key: entry.get().strip() for key, entry in entries.items()}
        required = ("code", "model", "category", "color", "size")
        if any(not values[key] for key in required):
            messagebox.showwarning(
                "Informations manquantes",
                "Veuillez remplir tous les champs du vêtement.",
                parent=self.root,
            )
            return
        try:
            daily_price = int(values["daily_price"])
            deposit = int(values["deposit"])
            if daily_price < 0 or deposit < 0:
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                "Montant invalide",
                "Le prix de location et la caution doivent être des nombres positifs ou nuls.",
                parent=self.root,
            )
            return
        try:
            with self.connection:
                self.connection.execute(
                    """
                    INSERT INTO garments (
                        shop_id, garment_code, model, category, color, size,
                        state, daily_price, deposit
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        self.account.shop_id,
                        values["code"],
                        values["model"],
                        values["category"],
                        values["color"],
                        values["size"],
                        values["state"],
                        daily_price,
                        deposit,
                    ),
                )
        except sqlite3.IntegrityError as error:
            if "garments.shop_id, garments.garment_code" in str(error):
                messagebox.showwarning(
                    "Matricule déjà utilisé",
                    "Ce matricule existe déjà dans votre magasin.",
                    parent=self.root,
                )
                return
            messagebox.showwarning(
                "Impossible d’enregistrer le vêtement",
                "Vérifiez les informations saisies puis réessayez.",
                parent=self.root,
            )
            return
        self.show_subshop_workspace(self.clear_window(padding=0), "Stock")

    def show_supervisor_dashboard(self, outer: ttk.Frame) -> None:
        background = "#f4f7fb"
        navy = "#14243b"
        blue = "#2866b2"
        text = "#1c2738"
        muted = "#65738a"
        border = "#dce4ef"
        white = "#ffffff"

        sidebar = tk.Frame(outer, bg=navy, width=220)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        tk.Label(
            sidebar,
            text="Gestion Location",
            bg=navy,
            fg=white,
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w", padx=24, pady=(28, 32))

        nav_items = (
            ("Sous-magasins", True),
            ("Rapports", False),
            ("Synchronisation", False),
        )
        for label, selected in nav_items:
            tk.Button(
                sidebar,
                text=label,
                command=(
                    lambda page=label: self.show_coming_soon(page)
                    if page != "Sous-magasins"
                    else None
                ),
                bg=blue if selected else navy,
                fg=white if selected else "#d2dbea",
                activebackground=blue if selected else "#203754",
                activeforeground=white,
                relief="flat",
                bd=0,
                anchor="w",
                padx=14,
                font=("Segoe UI", 10, "bold" if selected else "normal"),
                cursor="hand2",
            ).pack(fill="x", padx=16, pady=4, ipady=8)

        tk.Frame(sidebar, bg=navy).pack(fill="both", expand=True)
        tk.Label(
            sidebar,
            text="Superviseur",
            bg=navy,
            fg="#d2dbea",
            font=("Segoe UI", 10),
        ).pack(anchor="w", padx=24, pady=(0, 8))
        for label, command in (
            ("Verrouiller la session", self.lock_session),
            ("Se déconnecter", self.show_login),
        ):
            tk.Button(
                sidebar,
                text=label,
                command=command,
                bg=navy,
                fg="#d2dbea",
                activebackground="#203754",
                activeforeground=white,
                relief="flat",
                bd=0,
                anchor="w",
                padx=8,
                font=("Segoe UI", 10),
                cursor="hand2",
            ).pack(fill="x", padx=16, pady=(0, 5))

        main = tk.Frame(outer, bg=background)
        main.pack(side="left", fill="both", expand=True)
        content = tk.Frame(main, bg=background)
        content.pack(fill="both", expand=True, padx=38, pady=30)

        header = tk.Frame(content, bg=background)
        header.pack(fill="x", pady=(0, 20))
        tk.Label(
            header,
            text="Sous-magasins",
            bg=background,
            fg=text,
            font=("Segoe UI", 24, "bold"),
        ).pack(side="left", anchor="w")
        header_actions = tk.Frame(header, bg=background)
        header_actions.pack(side="right")
        tk.Button(
            header_actions,
            text="+ Créer un superviseur",
            command=self.create_supervisor_dialog,
            bg=white,
            fg=blue,
            activebackground="#edf4fc",
            activeforeground=blue,
            relief="solid",
            bd=1,
            padx=16,
            pady=10,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        ).pack(side="left", padx=(0, 10))
        tk.Button(
            header_actions,
            text="+ Créer un sous-magasin",
            command=self.create_subshop_dialog,
            bg=blue,
            fg=white,
            activebackground="#1e5597",
            activeforeground=white,
            relief="flat",
            bd=0,
            padx=18,
            pady=11,
            font=("Segoe UI", 10, "bold"),
            cursor="hand2",
        ).pack(side="left")

        shops = self.get_subshops()
        active_count = sum(shop["active"] for shop in shops)
        metrics = tk.Frame(content, bg=background)
        metrics.pack(fill="x", pady=(0, 20))
        for column in range(3):
            metrics.grid_columnconfigure(column, weight=1, uniform="metric")
        self.add_metric_card(metrics, 0, "Sous-magasins actifs", str(active_count))
        self.add_metric_card(metrics, 1, "Locations en cours", "—")
        self.add_metric_card(metrics, 2, "Encaissé aujourd’hui", "—")

        table_card = tk.Frame(
            content,
            bg=white,
            highlightbackground=border,
            highlightthickness=1,
        )
        table_card.pack(fill="x")
        table = tk.Frame(table_card, bg=white)
        table.pack(fill="x", padx=20, pady=14)
        column_weights = (3, 2, 1, 1, 2)
        for column, weight in enumerate(column_weights):
            table.grid_columnconfigure(column, weight=weight, uniform="table")
        headings = ("Magasin", "Dernière synchro", "Déclaration", "Compte", "Actions")
        for column, label in enumerate(headings):
            tk.Label(
                table,
                text=label,
                bg=white,
                fg=muted,
                font=("Segoe UI", 9, "bold"),
                anchor="w",
            ).grid(row=0, column=column, sticky="ew", padx=(12, 8), pady=(8, 10))
        tk.Frame(table, bg="#e5ebf3", height=1).grid(
            row=1, column=0, columnspan=5, sticky="ew"
        )

        if not shops:
            tk.Label(
                table,
                text="Aucun sous-magasin. Créez-en un pour commencer.",
                bg=white,
                fg=muted,
                font=("Segoe UI", 10),
                anchor="w",
            ).grid(row=2, column=0, columnspan=5, sticky="ew", padx=12, pady=22)
        for index, shop in enumerate(shops, start=2):
            row_bg = white
            tk.Label(
                table,
                text=f"{shop['shop_code']} · {shop['name']}",
                bg=row_bg,
                fg=text,
                font=("Segoe UI", 10, "bold"),
                anchor="w",
            ).grid(row=index, column=0, sticky="ew", padx=(12, 8), pady=12)
            tk.Label(
                table,
                text="—",
                bg=row_bg,
                fg=text,
                font=("Segoe UI", 10),
                anchor="w",
            ).grid(row=index, column=1, sticky="ew", padx=8, pady=12)
            self.add_status_badge(
                table,
                index,
                2,
                "Non configurée",
                "#edf1f6",
                "#56657a",
            )
            account_status = "Actif" if shop["active"] else "Désactivé"
            self.add_status_badge(
                table,
                index,
                3,
                account_status,
                "#dcefe5" if shop["active"] else "#e7ebf1",
                "#18764e" if shop["active"] else "#48566a",
            )
            buttons = tk.Frame(table, bg=white)
            buttons.grid(row=index, column=4, sticky="w", padx=8, pady=7)
            for label, command in (
                ("Voir", lambda shop_id=shop["id"]: self.show_subshop_details(shop_id)),
                (
                    "Réinitialiser",
                    lambda shop_id=shop["id"]: self.reset_subshop_dialog(shop_id),
                ),
            ):
                tk.Button(
                    buttons,
                    text=label,
                    command=command,
                    bg=white,
                    fg=blue,
                    activebackground="#edf4fc",
                    activeforeground=blue,
                    relief="solid",
                    bd=1,
                    padx=8,
                    pady=5,
                    font=("Segoe UI", 9, "bold"),
                    cursor="hand2",
                ).pack(side="left", padx=(0, 5))
            tk.Frame(table, bg="#e9eef5", height=1).grid(
                row=index + 1,
                column=0,
                columnspan=5,
                sticky="ew",
            )

        tk.Label(
            content,
            text="Les données affichées proviennent de cette base locale. "
            "La synchronisation sera ajoutée ultérieurement.",
            bg=background,
            fg=muted,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x", pady=(16, 0))

    def add_metric_card(
        self, parent: tk.Frame, column: int, label: str, value: str
    ) -> None:
        card = tk.Frame(
            parent,
            bg="#ffffff",
            highlightbackground="#dce4ef",
            highlightthickness=1,
        )
        card.grid(row=0, column=column, sticky="nsew", padx=(0, 14))
        tk.Label(
            card,
            text=label,
            bg="#ffffff",
            fg="#65738a",
            font=("Segoe UI", 10),
            anchor="w",
        ).pack(fill="x", padx=20, pady=(18, 4))
        tk.Label(
            card,
            text=value,
            bg="#ffffff",
            fg="#1c2738",
            font=("Segoe UI", 22, "bold"),
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 17))

    def add_status_badge(
        self,
        parent: tk.Frame,
        row: int,
        column: int,
        label: str,
        background: str,
        foreground: str,
    ) -> None:
        tk.Label(
            parent,
            text=label,
            bg=background,
            fg=foreground,
            font=("Segoe UI", 9, "bold"),
            padx=9,
            pady=4,
        ).grid(row=row, column=column, sticky="w", padx=8, pady=10)

    def get_subshops(self) -> list[dict[str, object]]:
        rows = self.connection.execute(
            """
            SELECT shops.id, shops.name, shops.shop_code,
                   shops.is_enabled AS shop_enabled,
                   users.is_enabled AS user_enabled
            FROM shops
            LEFT JOIN users ON users.id = (
                SELECT id FROM users
                WHERE users.shop_id = shops.id AND users.role = 'subshop'
                ORDER BY id LIMIT 1
            )
            ORDER BY shops.shop_code COLLATE NOCASE
            """
        ).fetchall()
        return [
            {
                "id": row["id"],
                "name": row["name"],
                "shop_code": row["shop_code"],
                "active": bool(row["shop_enabled"]) and bool(row["user_enabled"]),
            }
            for row in rows
        ]

    def show_coming_soon(self, page: str) -> None:
        messagebox.showinfo(
            page,
            f"La rubrique « {page} » n’est pas encore disponible.",
            parent=self.root,
        )

    def create_supervisor_dialog(self) -> None:
        if self.account is None or self.account.role != "supervisor":
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Créer un compte superviseur")
        dialog.transient(self.root)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Nouveau superviseur", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            frame,
            text="Un code de récupération individuel sera généré pour ce compte.",
            style="Subtitle.TLabel",
            wraplength=420,
        ).pack(anchor="w", pady=(4, 12))

        username = self.add_entry(frame, "Nom d’utilisateur")
        password = self.add_entry(frame, "Mot de passe (10 caractères minimum)", secret=True)
        confirmation = self.add_entry(frame, "Confirmer le mot de passe", secret=True)

        def create_account() -> None:
            if password.get() != confirmation.get():
                messagebox.showwarning(
                    "Mots de passe différents",
                    "Veuillez saisir le même mot de passe deux fois.",
                    parent=dialog,
                )
                return
            try:
                account, recovery_code = create_supervisor_account(
                    self.connection,
                    username.get(),
                    password.get(),
                )
            except ValueError as error:
                messagebox.showwarning(
                    "Création impossible",
                    str(error),
                    parent=dialog,
                )
                return
            except sqlite3.IntegrityError as error:
                details = (
                    "Ce nom d’utilisateur est déjà utilisé."
                    if "users.username" in str(error)
                    else str(error)
                )
                messagebox.showwarning(
                    "Création impossible",
                    details,
                    parent=dialog,
                )
                return

            dialog.destroy()
            messagebox.showinfo(
                "Compte superviseur créé",
                f"Compte : {account.username}\n\n"
                "Conservez ce code de récupération. Il ne sera affiché qu’une seule fois :\n\n"
                f"{recovery_code}",
                parent=self.root,
            )

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(18, 0))
        ttk.Button(buttons, text="Annuler", command=dialog.destroy).pack(side="left")
        ttk.Button(
            buttons,
            text="Créer le compte",
            command=create_account,
            style="Primary.TButton",
        ).pack(side="right")

    def show_subshop_details(self, shop_id: int) -> None:
        row = self.connection.execute(
            """
            SELECT shops.name, shops.shop_code, shops.created_at,
                   shops.is_enabled AS shop_enabled,
                   users.username, users.is_enabled AS user_enabled
            FROM shops
            LEFT JOIN users ON users.id = (
                SELECT id FROM users
                WHERE users.shop_id = shops.id AND users.role = 'subshop'
                ORDER BY id LIMIT 1
            )
            WHERE shops.id = ?
            """,
            (shop_id,),
        ).fetchone()
        if row is None:
            messagebox.showwarning(
                "Sous-magasin introuvable",
                "Ce sous-magasin n’existe plus.",
                parent=self.root,
            )
            return
        account_status = (
            "Actif"
            if row["shop_enabled"] and row["user_enabled"]
            else "Désactivé"
            if row["username"]
            else "Aucun compte associé"
        )
        messagebox.showinfo(
            f"Sous-magasin {row['shop_code']}",
            f"Nom : {row['name']}\n"
            f"Code : {row['shop_code']}\n"
            f"Compte : {row['username'] or 'Aucun'}\n"
            f"État : {account_status}\n"
            f"Créé le : {row['created_at']}",
            parent=self.root,
        )

    def reset_subshop_dialog(self, shop_id: int) -> None:
        if not messagebox.askyesno(
            "Réinitialiser le compte",
            "Un mot de passe temporaire sera généré et l’utilisateur devra le changer "
            "à sa prochaine connexion. Continuer ?",
            parent=self.root,
        ):
            return
        try:
            temporary_password = reset_subshop_password(self.connection, shop_id)
        except ValueError as error:
            messagebox.showwarning(
                "Réinitialisation impossible", str(error), parent=self.root
            )
            return
        messagebox.showinfo(
            "Nouveau mot de passe temporaire",
            "Transmettez ce mot de passe à l’utilisateur. Il ne sera affiché qu’une fois :\n\n"
            f"{temporary_password}",
            parent=self.root,
        )

    def add_entry(
        self, parent: ttk.Frame, label: str, secret: bool = False
    ) -> ttk.Entry:
        ttk.Label(parent, text=label).pack(anchor="w", pady=(8, 4))
        entry = ttk.Entry(parent, show="*" if secret else "")
        entry.pack(fill="x")
        return entry

    def change_password_dialog(self, account: Account) -> bool:
        current = simpledialog.askstring(
            "Change password", "Current password:", show="*", parent=self.root
        )
        if current is None:
            return False
        new_password = simpledialog.askstring(
            "Change password", "New password (at least 10 characters):", show="*", parent=self.root
        )
        if new_password is None:
            return False
        confirmation = simpledialog.askstring(
            "Change password", "Confirm new password:", show="*", parent=self.root
        )
        if confirmation is None:
            return False
        if new_password != confirmation:
            messagebox.showwarning(
                "Passwords do not match", "Enter the same password twice.", parent=self.root
            )
            return False
        try:
            change_password(self.connection, account.id, current, new_password)
        except (AuthenticationError, PasswordPolicyError) as error:
            messagebox.showwarning("Could not change password", str(error), parent=self.root)
            return False
        return True

    def recover_dialog(self) -> None:
        username = simpledialog.askstring(
            "Account recovery", "Supervisor username:", parent=self.root
        )
        if username is None:
            return
        code = simpledialog.askstring("Account recovery", "Recovery code:", parent=self.root)
        if code is None:
            return
        password = simpledialog.askstring(
            "Account recovery", "New password (at least 10 characters):", show="*", parent=self.root
        )
        if password is None:
            return
        confirm = simpledialog.askstring(
            "Account recovery", "Confirm new password:", show="*", parent=self.root
        )
        if confirm is None:
            return
        if password != confirm:
            messagebox.showwarning(
                "Passwords do not match", "Enter the same password twice.", parent=self.root
            )
            return
        try:
            replacement_code = recover_supervisor_account(
                self.connection, username, code, password
            )
        except (AuthenticationError, PasswordPolicyError) as error:
            messagebox.showwarning("Could not recover account", str(error), parent=self.root)
            return
        messagebox.showinfo(
            "Save your new recovery code",
            "The previous recovery code has been replaced. Save this new code:\n\n"
            f"{replacement_code}",
            parent=self.root,
        )

    def create_subshop_dialog(self) -> None:
        if self.account is None or self.account.role != "supervisor":
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("Create sub-shop account")
        dialog.transient(self.root)
        dialog.grab_set()
        frame = ttk.Frame(dialog, padding=24)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="New sub-shop", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            frame,
            text="A temporary password will be generated and must be changed on first sign-in.",
            style="Subtitle.TLabel",
            wraplength=420,
        ).pack(anchor="w", pady=(4, 12))

        shop_name = self.add_entry(frame, "Shop name")
        shop_code = self.add_entry(frame, "Shop code")
        username = self.add_entry(frame, "Account username")

        def create_account() -> None:
            try:
                account, temporary_password = create_subshop_account(
                    self.connection,
                    username.get(),
                    shop_name.get(),
                    shop_code.get(),
                )
            except (ValueError, sqlite3.IntegrityError) as error:
                messagebox.showwarning(
                    "Could not create account", str(error), parent=dialog
                )
                return

            messagebox.showinfo(
                "Sub-shop account created",
                f"Shop: {shop_name.get().strip()}\n"
                f"Username: {account.username}\n"
                f"Temporary password: {temporary_password}\n\n"
                "Save this password now. It cannot be shown again.",
                parent=dialog,
            )
            dialog.destroy()

        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(18, 0))
        ttk.Button(buttons, text="Cancel", command=dialog.destroy).pack(side="left")
        ttk.Button(
            buttons,
            text="Create account",
            command=create_account,
            style="Primary.TButton",
        ).pack(side="right")

    def reset_inactivity_timer(self, _event: tk.Event | None = None) -> None:
        if self.account is None:
            return
        if self.inactivity_job is not None:
            self.root.after_cancel(self.inactivity_job)
        self.inactivity_job = self.root.after(10 * 60 * 1000, self.lock_session)

    def lock_session(self) -> None:
        if self.account is None:
            return
        account = self.account
        self.account = None
        self.inactivity_job = None

        while True:
            password = simpledialog.askstring(
                "Session locked",
                f"Enter the password for {account.username} to unlock:",
                show="*",
                parent=self.root,
            )
            if password is None:
                self.close()
                return
            try:
                self.account = authenticate(self.connection, account.username, password)
            except AuthenticationError as error:
                messagebox.showwarning("Could not unlock", str(error), parent=self.root)
                continue
            self.show_dashboard()
            return

    def close(self) -> None:
        if self.inactivity_job is not None:
            self.root.after_cancel(self.inactivity_job)
            self.inactivity_job = None
        self.connection.close()
        self.root.destroy()


def run() -> None:
    database_path = initialize_database()
    connection = open_database(database_path)
    root = tk.Tk()
    GestionLocationApp(root, connection)
    root.mainloop()


if __name__ == "__main__":
    run()
