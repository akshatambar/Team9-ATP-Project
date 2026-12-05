"""
gui.py - Graphical interface for TROPHIX (Online Food Ordering System)

This file is an add-on to the original project. It does NOT modify database.py,
cart.py, checkout.py or main.py. It imports them and works with the same MySQL
database:

  * database.py  -> con, cursor (the shared MySQL connection), init_db, seed_discounts
  * cart.py      -> view_cart       (reads the user's cart from the `cart` table)
  * checkout.py  -> apply_best_discount (picks the best offer from the `discounts` table)

The original functions that rely on input()/print() (login, add_to_cart,
remove_from_cart, checkout, ...) cannot drive a GUI, so this file has small
GUI-side helpers (the "gui_" functions below) that run the same SQL on the same
tables.

Run with:  python gui.py
"""

import contextlib
import io
import random
import re
import sys
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime, timedelta

import customtkinter as ctk

try:
    from mysql.connector.errors import IntegrityError, Error as MySQLError
    from database import con, cursor, init_db, seed_discounts
    from cart import view_cart
    from checkout import apply_best_discount
    DB_IMPORT_ERROR = None
except Exception as exc:  # MySQL not running, wrong password, missing package...
    DB_IMPORT_ERROR = exc
    IntegrityError = MySQLError = Exception


# ============================================================================
#  Design tokens
# ============================================================================

BG = "#F6F1E7"            # warm cream page background
SURFACE = "#FFFDF8"       # cards
SURFACE_ALT = "#F1EADB"   # subtle panels
BORDER = "#E4DACA"
FOREST = "#2E4A3B"        # primary
FOREST_HOVER = "#223A2D"
FOREST_SOFT = "#E2EADF"
TERRA = "#C2653C"         # accent
TERRA_HOVER = "#A8532E"
TERRA_SOFT = "#F7E4D8"
INK = "#2A2925"           # main text
MUTED = "#7A746A"         # secondary text
CREAM = "#FBF7EF"
ERROR = "#B23B2E"
GOLD = "#B07F2A"

TILE_COLORS = ["#3F5E4B", "#B9673F", "#6B6A3A", "#A9803A", "#6E4A55", "#4A5A63"]

SANS = "Helvetica"
SERIF = "Georgia"

MAX_QTY = 20


def F(size, bold=False, serif=False):
    """Font tuple used everywhere so typography stays consistent."""
    return (SERIF if serif else SANS, size, "bold" if bold else "normal")


def pick_family(root, preferences, fallback):
    available = set(tkfont.families(root))
    for fam in preferences:
        if fam in available:
            return fam
    return fallback


def money(value):
    value = round(float(value), 2)
    if value == int(value):
        return f"₹{int(value):,}"
    return f"₹{value:,.2f}"


def initials(name):
    words = [w for w in re.split(r"\s+", name) if w and w[0].isalpha()]
    return "".join(w[0] for w in words[:2]).upper() or name[:2].upper()


# ============================================================================
#  Database helpers (GUI-side). They use the original connection and tables.
# ============================================================================

def gui_safe_startup():
    """
    First-run setup that never erases user data.

    The original init_db() drops the orders, cart and discounts tables, so it is
    only called here when those tables hold no orders and no cart items (that is,
    on a brand-new database). Otherwise the existing data is left untouched.
    """
    cursor.execute("SHOW TABLES")
    tables = {(t[0].decode() if isinstance(t[0], (bytes, bytearray)) else t[0]).lower()
              for t in cursor.fetchall()}
    needed = {"restaurants", "menu_items", "users", "discounts", "cart", "orders"}

    def count(table):
        if table not in tables:
            return 0
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        return cursor.fetchone()[0]

    user_data_exists = count("orders") > 0 or count("cart") > 0
    setup_needed = (not needed.issubset(tables) or count("restaurants") == 0
                    or count("menu_items") == 0)

    if setup_needed:
        if user_data_exists:
            raise RuntimeError(
                "Some project tables are missing, but orders/cart data exists.\n"
                "Startup was stopped so that no data is deleted.")
        init_db()           # original function: creates tables + restaurants + menus
    seed_discounts()        # original function: only inserts if discounts is empty


def gui_login(mobile):
    cursor.execute("SELECT user_id, name FROM users WHERE mobile=%s", (mobile,))
    rows = cursor.fetchall()
    return rows[0] if rows else None


def gui_signup(name, mobile, address):
    cursor.execute("INSERT INTO users (name, mobile, address) VALUES (%s, %s, %s)",
                   (name, mobile, address))
    con.commit()
    return cursor.lastrowid


def gui_user(uid):
    cursor.execute("SELECT name, mobile, address FROM users WHERE user_id=%s", (uid,))
    rows = cursor.fetchall()
    return rows[0] if rows else None


def gui_restaurants():
    cursor.execute("SELECT restaurant_id, name, location, cuisine, delivery_time, rating "
                   "FROM restaurants ORDER BY restaurant_id")
    return cursor.fetchall()


def gui_restaurant(rid):
    cursor.execute("SELECT restaurant_id, name, location, cuisine, delivery_time, rating "
                   "FROM restaurants WHERE restaurant_id=%s", (rid,))
    rows = cursor.fetchall()
    return rows[0] if rows else None


def gui_menu(rid):
    cursor.execute("SELECT item_id, item_name, description, rating, price FROM menu_items "
                   "WHERE restaurant_id=%s ORDER BY item_id", (rid,))
    return cursor.fetchall()


def gui_offers():
    cursor.execute("SELECT description FROM discounts ORDER BY pct_off DESC")
    return [r[0] for r in cursor.fetchall()]


def gui_cart(uid):
    """Uses the ORIGINAL view_cart(); its terminal printout is silenced.
    Returns rows of (item_id, item_name, quantity, price, line_total)."""
    with contextlib.redirect_stdout(io.StringIO()):
        return view_cart(uid)


def gui_cart_restaurant(uid):
    """(restaurant_id, name) of the items currently in the cart, or None."""
    cursor.execute("""
        SELECT DISTINCT r.restaurant_id, r.name
        FROM cart c JOIN menu_items m ON c.item_id = m.item_id
        JOIN restaurants r ON m.restaurant_id = r.restaurant_id
        WHERE c.user_id = %s
    """, (uid,))
    rows = cursor.fetchall()
    return rows[0] if rows else None


def gui_set_quantity(uid, iid, qty):
    """Same SQL as the original add_to_cart / remove_from_cart, without input()."""
    if qty <= 0:
        cursor.execute("DELETE FROM cart WHERE user_id=%s AND item_id=%s", (uid, iid))
    else:
        cursor.execute("SELECT quantity FROM cart WHERE user_id=%s AND item_id=%s", (uid, iid))
        if cursor.fetchall():
            cursor.execute("UPDATE cart SET quantity=%s WHERE user_id=%s AND item_id=%s",
                           (qty, uid, iid))
        else:
            cursor.execute("INSERT INTO cart (user_id, item_id, quantity) VALUES (%s, %s, %s)",
                           (uid, iid, qty))
    con.commit()


def gui_clear_cart(uid):
    cursor.execute("DELETE FROM cart WHERE user_id=%s", (uid,))
    con.commit()


def gui_place_order(uid, rest_name, subtotal, save, final, eta):
    """Same INSERT as the original checkout(); returns the new order_id."""
    try:
        cursor.execute("""
            INSERT INTO orders (user_id, restaurant, total_amt, discount_amt, final_amt, order_time, delivery_time)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, (uid, rest_name, subtotal, save, final, datetime.now(), eta))
        order_id = cursor.lastrowid
        cursor.execute("DELETE FROM cart WHERE user_id=%s", (uid,))
        con.commit()
        return order_id
    except Exception:
        con.rollback()
        raise


def gui_orders(uid):
    cursor.execute("SELECT order_id, restaurant, total_amt, discount_amt, final_amt, order_time, "
                   "delivery_time FROM orders WHERE user_id=%s ORDER BY order_id DESC", (uid,))
    return cursor.fetchall()


# ============================================================================
#  Small reusable widgets
# ============================================================================

def card(parent, **kw):
    opts = dict(fg_color=SURFACE, corner_radius=14, border_width=1, border_color=BORDER)
    opts.update(kw)
    return ctk.CTkFrame(parent, **opts)


def label(parent, text, size=13, bold=False, serif=False, color=INK, **kw):
    return ctk.CTkLabel(parent, text=text, font=F(size, bold, serif), text_color=color,
                        anchor=kw.pop("anchor", "w"), justify=kw.pop("justify", "left"), **kw)


def primary_button(parent, text, command, **kw):
    opts = dict(fg_color=FOREST, hover_color=FOREST_HOVER, text_color=CREAM,
                corner_radius=10, height=44, font=F(14, True))
    opts.update(kw)
    return ctk.CTkButton(parent, text=text, command=command, **opts)


def accent_button(parent, text, command, **kw):
    opts = dict(fg_color=TERRA, hover_color=TERRA_HOVER)
    opts.update(kw)
    return primary_button(parent, text, command, **opts)


def ghost_button(parent, text, command, **kw):
    opts = dict(fg_color="transparent", hover_color=SURFACE_ALT, text_color=FOREST,
                border_width=1, border_color=BORDER, corner_radius=10, height=40, font=F(13, True))
    opts.update(kw)
    return ctk.CTkButton(parent, text=text, command=command, **opts)


def entry(parent, placeholder, **kw):
    opts = dict(height=44, corner_radius=10, border_width=1, border_color=BORDER,
                fg_color=SURFACE, text_color=INK, placeholder_text_color="#A9A398", font=F(14))
    opts.update(kw)
    return ctk.CTkEntry(parent, placeholder_text=placeholder, **opts)


def divider(parent, pady=10):
    ctk.CTkFrame(parent, height=1, fg_color=BORDER).pack(fill="x", pady=pady)


def pill(parent, text, fg=FOREST_SOFT, color=FOREST, size=12):
    return ctk.CTkLabel(parent, text=f"  {text}  ", font=F(size, True), text_color=color,
                        fg_color=fg, corner_radius=8, height=24)


def circle(parent, size, fill, text, text_color, font):
    """A true circle with centred text (CTkLabel pads its width, so use a frame)."""
    f = ctk.CTkFrame(parent, width=size, height=size, corner_radius=size // 2, fg_color=fill)
    f.pack_propagate(False)
    ctk.CTkLabel(f, text=text, text_color=text_color, font=font, fg_color="transparent").place(
        relx=0.5, rely=0.5, anchor="center")
    return f


def bind_click(widget, callback):
    """Make a whole card (and everything inside it) clickable."""
    widget.bind("<Button-1>", lambda e: callback())
    try:
        widget.configure(cursor="hand2")
    except (tk.TclError, ValueError, AttributeError):
        pass
    for child in widget.winfo_children():
        bind_click(child, callback)


class Stepper(ctk.CTkFrame):
    """[ − qty + ] control that reports the new quantity."""

    def __init__(self, master, qty, on_change):
        super().__init__(master, fg_color=FOREST, corner_radius=9, height=36)
        btn = dict(width=32, height=32, corner_radius=8, fg_color="transparent",
                   hover_color=FOREST_HOVER, text_color=CREAM, font=F(16, True))
        ctk.CTkButton(self, text="−", command=lambda: on_change(qty - 1), **btn).pack(side="left", padx=(2, 0), pady=2)
        ctk.CTkLabel(self, text=str(qty), width=30, font=F(14, True), text_color=CREAM).pack(side="left")
        ctk.CTkButton(self, text="+", command=lambda: on_change(qty + 1), **btn).pack(side="left", padx=(0, 2), pady=2)


class Dialog(ctk.CTkToplevel):
    """Simple modal confirmation dialog in the app's style."""

    def __init__(self, app, title, message, confirm_text, on_confirm,
                 cancel_text="Cancel", busy_text=None):
        super().__init__(app)
        self.app, self.on_confirm, self.busy_text = app, on_confirm, busy_text
        self.title(title)
        self.configure(fg_color=SURFACE)
        self.resizable(False, False)
        self.transient(app)

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=28, pady=24)
        label(body, title, 20, True, True).pack(anchor="w")
        self.msg = label(body, message, 14, color=MUTED, wraplength=380)
        self.msg.pack(anchor="w", pady=(8, 22))

        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x")
        self.ok = primary_button(row, confirm_text, self._confirm, height=42)
        self.ok.pack(side="right")
        self.cancel = ghost_button(row, cancel_text, self.destroy, height=42)
        self.cancel.pack(side="right", padx=(0, 10))

        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        w, h = max(440, self.winfo_reqwidth()), self.winfo_reqheight()
        x = app.winfo_rootx() + (app.winfo_width() - w) // 2
        y = app.winfo_rooty() + (app.winfo_height() - h) // 3
        self.geometry(f"{w}x{h}+{max(x, 0)}+{max(y, 0)}")
        self.after(60, self._grab)

    def _grab(self):
        try:
            self.lift()
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            self.after(60, self._grab)

    def _confirm(self):
        if self.busy_text:
            self.ok.configure(state="disabled", text="Please wait...")
            self.cancel.configure(state="disabled")
            self.msg.configure(text=self.busy_text)
            self.after(900, self._finish)
        else:
            self._finish()

    def _finish(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()
        self.on_confirm()


# ============================================================================
#  Main application
# ============================================================================

class TrophixApp(ctk.CTk):

    def __init__(self):
        super().__init__()
        global SANS, SERIF
        SANS = pick_family(self, ["Segoe UI", "Helvetica Neue", "Inter", "DejaVu Sans", "Arial"], "Helvetica")
        SERIF = pick_family(self, ["Georgia", "Cambria", "DejaVu Serif", "Times New Roman"], "Times")

        self.title("TROPHIX — Online Food Ordering")
        self.configure(fg_color=BG)
        w, h = 1220, 790
        self.geometry(f"{w}x{h}+{max((self.winfo_screenwidth() - w) // 2, 0)}+"
                      f"{max((self.winfo_screenheight() - h) // 2 - 20, 0)}")
        self.minsize(1060, 700)

        self.uid = None
        self.user = None          # (name, mobile, address)
        self.current = None       # name of the screen on display
        self.last_order = None
        self._toast_job = None

        self.root_frame = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.root_frame.pack(fill="both", expand=True)
        self.toast_label = ctk.CTkLabel(self, text="", fg_color=INK, text_color=CREAM,
                                        corner_radius=10, font=F(13, True), height=40)

        self.report_callback_exception = self._on_error
        self.show_login()

    # ------------------------------------------------------------------ utils
    def _on_error(self, exc_type, exc, tb):
        import traceback
        traceback.print_exception(exc_type, exc, tb)
        if isinstance(exc, MySQLError):
            msg = f"A database error occurred:\n{exc}"
        else:
            msg = f"Something went wrong:\n{exc}"
        Dialog(self, "Error", msg, "OK", lambda: None, cancel_text="Close")

    def toast(self, text, color=INK):
        if self._toast_job:
            self.after_cancel(self._toast_job)
        self.toast_label.configure(text=f"   {text}   ", fg_color=color)
        self.toast_label.place(relx=0.5, rely=0.965, anchor="s")
        self.toast_label.lift()
        self._toast_job = self.after(2000, self.toast_label.place_forget)

    def clear(self, frame):
        for child in frame.winfo_children():
            child.destroy()

    # ================================================================ LOGIN
    def show_login(self, mode="login"):
        self.uid, self.user, self.current = None, None, "login"
        self.clear(self.root_frame)

        left = ctk.CTkFrame(self.root_frame, fg_color=FOREST, corner_radius=0, width=520)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        inner = ctk.CTkFrame(left, fg_color="transparent")
        inner.place(relx=0.12, rely=0.5, anchor="w")

        label(inner, "TROPHIX", 52, True, True, CREAM).pack(anchor="w")
        ctk.CTkFrame(inner, width=56, height=4, fg_color=TERRA, corner_radius=2).pack(anchor="w", pady=(4, 18))
        label(inner, "Chennai's favourite kitchens,\ndelivered warm to your door.", 20,
              serif=True, color="#DCE5D8").pack(anchor="w", pady=(0, 34))

        cursor.execute("SELECT COUNT(*) FROM restaurants")
        n_rest = cursor.fetchone()[0]
        for line in (f"{n_rest} handpicked restaurants",
                     "Best offer applied automatically",
                     "Pay by UPI, card or cash on delivery"):
            row = ctk.CTkFrame(inner, fg_color="transparent")
            row.pack(anchor="w", pady=6)
            ctk.CTkFrame(row, width=10, height=10, corner_radius=5, fg_color=TERRA).pack(side="left", padx=(0, 14))
            label(row, line, 15, color=CREAM).pack(side="left")

        label(left, "ATP Project  ·  Online Food Ordering System", 11, color="#9FB3A4").place(
            relx=0.12, rely=0.95, anchor="sw")

        right = ctk.CTkFrame(self.root_frame, fg_color=BG, corner_radius=0)
        right.pack(side="left", fill="both", expand=True)
        box = card(right, width=430)
        box.place(relx=0.5, rely=0.5, anchor="center")

        pad = ctk.CTkFrame(box, fg_color="transparent")
        pad.pack(padx=40, pady=36)

        tabs = ctk.CTkFrame(pad, fg_color=SURFACE_ALT, corner_radius=10, width=350, height=44)
        tabs.pack(fill="x", pady=(0, 26))
        tabs.pack_propagate(False)
        for key, text in (("login", "Log in"), ("signup", "Sign up")):
            on = key == mode
            ctk.CTkButton(tabs, text=text, height=36, corner_radius=8, font=F(13, True),
                          fg_color=FOREST if on else SURFACE_ALT,
                          hover_color=FOREST_HOVER if on else BORDER,
                          text_color=CREAM if on else INK,
                          command=lambda k=key: k != mode and self.show_login(k)
                          ).pack(side="left", fill="x", expand=True, padx=4, pady=4)

        form = ctk.CTkFrame(pad, fg_color="transparent")
        form.pack(fill="x")
        error = label(pad, "", 13, color=ERROR, wraplength=350)

        if mode == "login":
            label(form, "Welcome back", 26, True, True).pack(anchor="w")
            label(form, "Log in with your registered mobile number.", 13, color=MUTED).pack(anchor="w", pady=(2, 20))
            label(form, "Mobile number", 12, True, color=MUTED).pack(anchor="w", pady=(0, 4))
            mobile = entry(form, "10-digit mobile number", width=350)
            mobile.pack(fill="x")

            def do_login(*_):
                m = mobile.get().strip()
                if len(m) != 10 or not m.isdigit():
                    error.configure(text="Please enter a valid 10-digit mobile number.")
                    return
                row = gui_login(m)
                if not row:
                    error.configure(text="Account not found. New here? Choose Sign up above.")
                    return
                self.start_session(row[0], f"Welcome back, {row[1]}!")

            error.pack(anchor="w", pady=(10, 0))
            primary_button(pad, "Continue", do_login, width=350).pack(fill="x", pady=(14, 0))
            mobile.bind("<Return>", do_login)
            mobile.focus_set()
        else:
            label(form, "Create your account", 26, True, True).pack(anchor="w")
            label(form, "We'll deliver to the address you add here.", 13, color=MUTED).pack(anchor="w", pady=(2, 18))
            fields = {}
            for key, title, ph in (("name", "Full name", "e.g. Akshat Sharma"),
                                   ("mobile", "Mobile number", "10-digit mobile number"),
                                   ("address", "Delivery address", "House no., street, area")):
                label(form, title, 12, True, color=MUTED).pack(anchor="w", pady=(8, 4))
                fields[key] = entry(form, ph, width=350)
                fields[key].pack(fill="x")

            def do_signup(*_):
                n = fields["name"].get().strip()
                m = fields["mobile"].get().strip()
                a = fields["address"].get().strip()
                if not n or not a:
                    error.configure(text="Please fill in your name and delivery address.")
                    return
                if len(m) != 10 or not m.isdigit():
                    error.configure(text="Mobile number must be exactly 10 digits.")
                    return
                try:
                    uid = gui_signup(n, m, a)
                except IntegrityError:
                    error.configure(text="This mobile number is already registered. Try Log in instead.")
                    return
                self.start_session(uid, f"Account created. Welcome, {n}!")

            error.pack(anchor="w", pady=(10, 0))
            primary_button(pad, "Create account", do_signup, width=350).pack(fill="x", pady=(14, 0))
            for e in fields.values():
                e.bind("<Return>", do_signup)
            fields["name"].focus_set()

    def start_session(self, uid, message):
        self.uid = uid
        self.user = gui_user(uid)
        self.build_shell()
        self.show_home()
        self.toast(message, FOREST)

    def logout(self):
        Dialog(self, "Log out?", "You can log back in any time with your mobile number. "
               "Your cart will be saved.", "Log out", self.show_login)

    # ================================================================ SHELL
    def build_shell(self):
        self.clear(self.root_frame)
        bar = ctk.CTkFrame(self.root_frame, fg_color=SURFACE, corner_radius=0, height=68)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        ctk.CTkFrame(self.root_frame, fg_color=BORDER, height=1, corner_radius=0).pack(fill="x")

        brand = label(bar, "TROPHIX", 24, True, True, FOREST)
        brand.pack(side="left", padx=(36, 34))
        bind_click(brand, self.show_home)

        self.nav = {}
        for key, text, cmd in (("home", "Restaurants", self.show_home),
                               ("cart", "Cart", self.show_cart),
                               ("orders", "My Orders", self.show_orders)):
            b = ctk.CTkButton(bar, text=text, command=cmd, height=38, corner_radius=10,
                              font=F(14, True), fg_color="transparent", hover_color=SURFACE_ALT,
                              text_color=INK, width=110)
            b.pack(side="left", padx=4)
            self.nav[key] = b

        ghost_button(bar, "Log out", self.logout, width=90, height=36).pack(side="right", padx=(10, 36))
        first = self.user[0].split()[0] if self.user and self.user[0] else "there"
        avatar = circle(bar, 38, TERRA_SOFT, initials(self.user[0] if self.user else "?"), TERRA, F(13, True))
        label(bar, f"Hi, {first}", 14, True).pack(side="right", padx=(8, 0))
        avatar.pack(side="right")

        self.content = ctk.CTkFrame(self.root_frame, fg_color=BG, corner_radius=0)
        self.content.pack(fill="both", expand=True)

    def refresh_nav(self):
        count = sum(int(r[2]) for r in gui_cart(self.uid))
        self.nav["cart"].configure(text=f"Cart  ({count})" if count else "Cart")
        for key, b in self.nav.items():
            active = key == self.current
            b.configure(fg_color=FOREST_SOFT if active else "transparent",
                        text_color=FOREST if active else INK)

    def go(self, screen):
        self.current = screen
        self.clear(self.content)
        self.refresh_nav()

    # ================================================================ HOME
    def show_home(self):
        self.go("home")
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        page.pack(fill="both", expand=True, padx=36, pady=(26, 0))

        hero = ctk.CTkFrame(page, fg_color="transparent")
        hero.pack(fill="x")
        hour = datetime.now().hour
        part = "morning" if hour < 12 else "afternoon" if hour < 17 else "evening"
        first = self.user[0].split()[0] if self.user[0] else ""
        left = ctk.CTkFrame(hero, fg_color="transparent")
        left.pack(side="left")
        label(left, f"Good {part}, {first}", 30, True, True).pack(anchor="w")
        label(left, "What would you like to eat today?", 15, color=MUTED).pack(anchor="w", pady=(2, 0))

        search = entry(hero, "Search restaurants, cuisines or areas", width=380)
        search.pack(side="right", pady=(8, 0))

        offers = gui_offers()
        if offers:
            band = ctk.CTkFrame(page, fg_color=TERRA_SOFT, corner_radius=12)
            band.pack(fill="x", pady=(20, 4))
            label(band, "OFFERS", 12, True, color=TERRA).pack(side="left", padx=(18, 12), pady=12)
            label(band, "Auto-applied at checkout", 12, True, color=TERRA).pack(side="right", padx=18)
            label(band, "   ·   ".join(offers[:3]), 12, color=INK).pack(side="left", pady=12)

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.pack(fill="x", pady=(18, 8))
        count_lbl = label(head, "", 18, True)
        count_lbl.pack(side="left")

        grid = ctk.CTkScrollableFrame(page, fg_color="transparent", scrollbar_button_color=BORDER,
                                      scrollbar_button_hover_color="#D3C7B3")
        grid.pack(fill="both", expand=True)
        for c in range(3):
            grid.grid_columnconfigure(c, weight=1, uniform="col")

        restaurants = gui_restaurants()

        def render(*_):
            self.clear(grid)
            raw = search.get().strip()
            q = raw.lower()
            shown = [r for r in restaurants
                     if not q or q in r[1].lower() or q in (r[3] or "").lower() or q in (r[2] or "").lower()]
            count_lbl.configure(text=f"All restaurants  ({len(shown)})" if not q
                                else f"Results for “{raw}”  ({len(shown)})")
            if not shown:
                label(grid, "No restaurants match your search. Try a cuisine like “Pizza” or an area like “Mylapore”.",
                      14, color=MUTED).grid(row=0, column=0, columnspan=3, sticky="w", pady=30)
                return
            for i, r in enumerate(shown):
                self.restaurant_card(grid, r).grid(row=i // 3, column=i % 3, sticky="nsew", padx=8, pady=8)

        search.bind("<KeyRelease>", render)
        render()

    def restaurant_card(self, parent, r):
        rid, name, location, cuisine, eta, rating = r
        c = card(parent)
        tile = ctk.CTkFrame(c, fg_color=TILE_COLORS[(rid - 1) % len(TILE_COLORS)], corner_radius=10, height=104)
        tile.pack(fill="x", padx=8, pady=(8, 0))
        tile.pack_propagate(False)
        label(tile, initials(name), 34, True, True, CREAM).place(relx=0.06, rely=0.5, anchor="w")
        label(tile, (cuisine or "").upper(), 11, True, color="#F2E9DA").place(relx=0.94, rely=0.82, anchor="e")

        body = ctk.CTkFrame(c, fg_color="transparent")
        body.pack(fill="x", padx=18, pady=(12, 16))
        label(body, name, 16, True).pack(anchor="w")
        label(body, f"{cuisine}  ·  {location}", 13, color=MUTED).pack(anchor="w", pady=(2, 10))
        meta = ctk.CTkFrame(body, fg_color="transparent")
        meta.pack(anchor="w")
        pill(meta, f"{float(rating):.1f} ★").pack(side="left")
        label(meta, f"   {eta} min delivery", 13, color=MUTED).pack(side="left")

        bind_click(c, lambda: self.show_menu(rid))
        c.bind("<Enter>", lambda e: c.configure(border_color=TERRA))
        c.bind("<Leave>", lambda e: c.configure(border_color=BORDER))
        return c

    # ================================================================ MENU
    def show_menu(self, rid):
        rest = gui_restaurant(rid)
        if not rest:
            self.toast("Restaurant not found.", ERROR)
            return
        self.go("menu")
        self.menu_rest = rest
        rid, name, location, cuisine, eta, rating = rest
        items = gui_menu(rid)

        page = ctk.CTkFrame(self.content, fg_color="transparent")
        page.pack(fill="both", expand=True, padx=36, pady=(18, 0))

        ghost_button(page, "←  All restaurants", self.show_home, border_width=0, width=150,
                     height=32, anchor="w").pack(anchor="w")
        head = ctk.CTkFrame(page, fg_color="transparent")
        head.pack(fill="x", pady=(6, 14))
        label(head, name, 30, True, True).pack(anchor="w")
        meta = ctk.CTkFrame(head, fg_color="transparent")
        meta.pack(anchor="w", pady=(6, 0))
        pill(meta, f"{float(rating):.1f} ★").pack(side="left")
        for txt in (f"{cuisine}", f"{location}", f"{eta} min", f"{len(items)} dishes"):
            label(meta, f"   ·   {txt}", 13, color=MUTED).pack(side="left")

        cols = ctk.CTkFrame(page, fg_color="transparent")
        cols.pack(fill="both", expand=True)

        side = card(cols, width=320)
        side.pack(side="right", fill="y", padx=(18, 0), pady=(0, 24))
        side.pack_propagate(False)
        self.menu_side = side

        lst = ctk.CTkScrollableFrame(cols, fg_color="transparent", scrollbar_button_color=BORDER,
                                     scrollbar_button_hover_color="#D3C7B3")
        lst.pack(side="left", fill="both", expand=True)

        self.menu_actions = {}
        for iid, iname, desc, irating, price in items:
            row = card(lst, corner_radius=12)
            row.pack(fill="x", pady=5, padx=(0, 6))
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, padx=18, pady=14)
            label(info, iname, 15, True).pack(anchor="w")
            label(info, desc or "", 13, color=MUTED, wraplength=430).pack(anchor="w", pady=(2, 6))
            line = ctk.CTkFrame(info, fg_color="transparent")
            line.pack(anchor="w")
            label(line, money(price), 14, True).pack(side="left")
            label(line, f"     ★ {float(irating):.1f}", 12, True, color=GOLD).pack(side="left")

            holder = ctk.CTkFrame(row, fg_color="transparent", width=120, height=40)
            holder.pack(side="right", padx=18)
            holder.pack_propagate(False)
            self.menu_actions[iid] = (holder, iname, float(price))

        self.refresh_menu_state()

    def refresh_menu_state(self, only=None):
        qty = {r[0]: int(r[2]) for r in gui_cart(self.uid)}
        targets = [only] if only is not None else list(self.menu_actions)
        for iid in targets:
            holder, iname, _ = self.menu_actions[iid]
            self.clear(holder)
            q = qty.get(iid, 0)
            if q:
                Stepper(holder, q, lambda n, i=iid: self.change_qty(i, n)).pack(expand=True)
            else:
                ctk.CTkButton(holder, text="ADD", width=104, height=36, corner_radius=9,
                              fg_color=SURFACE, hover_color=TERRA_SOFT, text_color=TERRA,
                              border_width=1, border_color=TERRA, font=F(13, True),
                              command=lambda i=iid: self.change_qty(i, 1)).pack(expand=True)
        self.render_menu_side()
        self.refresh_nav()

    def render_menu_side(self):
        side = self.menu_side
        self.clear(side)
        inner = ctk.CTkFrame(side, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=22, pady=22)
        label(inner, "Your cart", 20, True, True).pack(anchor="w")

        rows = gui_cart(self.uid)
        cart_rest = gui_cart_restaurant(self.uid)
        if not rows:
            label(inner, "Your cart is empty.\nTap ADD on any dish to start your order.", 13,
                  color=MUTED).pack(anchor="w", pady=(10, 0))
            return
        if cart_rest and cart_rest[0] != self.menu_rest[0]:
            label(inner, f"Your cart has items from {cart_rest[1]}.", 13, color=MUTED,
                  wraplength=270).pack(anchor="w", pady=(10, 14))
            primary_button(inner, "View cart", self.show_cart).pack(fill="x")
            return

        label(inner, f"from {cart_rest[1]}", 13, color=MUTED).pack(anchor="w", pady=(0, 8))
        divider(inner, 6)
        for r in rows[:7]:
            line = ctk.CTkFrame(inner, fg_color="transparent")
            line.pack(fill="x", pady=3)
            label(line, f"{r[2]} × {r[1]}", 13, wraplength=190).pack(side="left")
            label(line, money(r[4]), 13).pack(side="right")
        if len(rows) > 7:
            label(inner, f"+ {len(rows) - 7} more item(s)", 12, color=MUTED).pack(anchor="w")
        divider(inner, 10)
        sub = sum(float(r[4]) for r in rows)
        tot = ctk.CTkFrame(inner, fg_color="transparent")
        tot.pack(fill="x")
        label(tot, "Subtotal", 15, True).pack(side="left")
        label(tot, money(sub), 15, True).pack(side="right")
        desc, save = apply_best_discount(sub)
        if save > 0:
            label(inner, f"You'll save {money(save)} with “{desc}”", 12, color=FOREST,
                  wraplength=270).pack(anchor="w", pady=(6, 0))
        accent_button(inner, "View cart  →", self.show_cart).pack(fill="x", side="bottom")

    def change_qty(self, iid, new_qty):
        holder, iname, _ = self.menu_actions[iid]
        rid, rname = self.menu_rest[0], self.menu_rest[1]
        if new_qty > MAX_QTY:
            self.toast(f"You can add up to {MAX_QTY} of an item.", ERROR)
            return
        cart_rest = gui_cart_restaurant(self.uid)
        if new_qty > 0 and cart_rest and cart_rest[0] != rid:
            def replace():
                gui_clear_cart(self.uid)
                gui_set_quantity(self.uid, iid, new_qty)
                self.refresh_menu_state()
                self.toast(f"New cart started · {iname} added", FOREST)
            Dialog(self, "Start a new cart?",
                   f"Your cart has items from {cart_rest[1]}. An order can only be from one "
                   f"restaurant. Clear it and add {iname} from {rname}?",
                   "Clear cart & add", replace)
            return
        old = {r[0]: int(r[2]) for r in gui_cart(self.uid)}.get(iid, 0)
        gui_set_quantity(self.uid, iid, new_qty)
        self.refresh_menu_state(only=iid)
        if new_qty == 0:
            self.toast(f"{iname} removed from cart")
        elif new_qty > old:
            self.toast(f"{iname} added to cart  ·  qty {new_qty}", FOREST)
        else:
            self.toast(f"{iname} quantity updated to {new_qty}")

    # ================================================================ CART
    def show_cart(self):
        self.go("cart")
        rows = gui_cart(self.uid)
        cart_rest = gui_cart_restaurant(self.uid)

        page = ctk.CTkFrame(self.content, fg_color="transparent")
        page.pack(fill="both", expand=True, padx=36, pady=(26, 24))

        if not rows:
            self.empty_state(page, "Your cart is empty",
                             "Browse restaurants and add a few dishes you love.",
                             "Browse restaurants", self.show_home)
            return

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.pack(fill="x", pady=(0, 16))
        label(head, "Your cart", 30, True, True).pack(side="left")
        label(head, f"   from {cart_rest[1]}", 15, color=MUTED).pack(side="left", pady=(10, 0))

        cols = ctk.CTkFrame(page, fg_color="transparent")
        cols.pack(fill="both", expand=True)

        side = card(cols, width=340)
        side.pack(side="right", fill="y", padx=(18, 0))
        side.pack_propagate(False)

        box = card(cols)
        box.pack(side="left", fill="both", expand=True)
        lst = ctk.CTkScrollableFrame(box, fg_color="transparent", scrollbar_button_color=BORDER)
        lst.pack(fill="both", expand=True, padx=8, pady=(10, 8))
        hdr = ctk.CTkFrame(lst, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(8, 6))
        label(hdr, "ITEM", 11, True, color=MUTED).pack(side="left")
        label(hdr, "", width=80).pack(side="right")
        label(hdr, "TOTAL", 11, True, color=MUTED, width=100, anchor="e").pack(side="right")
        label(hdr, "QUANTITY", 11, True, color=MUTED, width=150, anchor="center").pack(side="right")

        for iid, iname, qty, price, total in rows:
            ctk.CTkFrame(lst, height=1, fg_color=BORDER).pack(fill="x", padx=16)
            row = ctk.CTkFrame(lst, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=12)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True)
            label(info, iname, 15, True).pack(anchor="w")
            label(info, f"{money(price)} each", 12, color=MUTED).pack(anchor="w")

            ctk.CTkButton(row, text="Remove", width=80, height=30, fg_color="transparent",
                          hover_color=TERRA_SOFT, text_color=ERROR, font=F(12, True), corner_radius=8,
                          command=lambda i=iid, n=iname: self.cart_change(i, 0, n)).pack(side="right")
            label(row, money(total), 15, True, width=100, anchor="e").pack(side="right")
            sw = ctk.CTkFrame(row, fg_color="transparent", width=150, height=40)
            sw.pack(side="right")
            sw.pack_propagate(False)
            Stepper(sw, int(qty), lambda n, i=iid, nm=iname: self.cart_change(i, n, nm)).pack(expand=True)

        foot = ctk.CTkFrame(box, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=(0, 14))
        ghost_button(foot, "+  Add more items", lambda: self.show_menu(cart_rest[0]), width=160).pack(side="left")
        ctk.CTkButton(foot, text="Clear cart", width=100, height=40, fg_color="transparent",
                      hover_color=TERRA_SOFT, text_color=MUTED, font=F(13), corner_radius=10,
                      command=lambda: Dialog(self, "Clear cart?", "This removes every item from your cart.",
                                             "Clear cart", lambda: (gui_clear_cart(self.uid), self.show_cart(),
                                                                    self.toast("Cart cleared")))
                      ).pack(side="right")

        # bill summary
        inner = ctk.CTkFrame(side, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=24, pady=24)
        label(inner, "Bill summary", 20, True, True).pack(anchor="w", pady=(0, 12))
        subtotal = sum(float(r[4]) for r in rows)
        desc, save = apply_best_discount(subtotal)
        n_items = sum(int(r[2]) for r in rows)
        self.summary_line(inner, f"Item total ({n_items} item{'s' if n_items != 1 else ''})", money(subtotal))
        self.summary_line(inner, "Discount", f"− {money(save)}", FOREST)
        if desc:
            label(inner, desc, 12, color=FOREST, wraplength=280).pack(anchor="w", pady=(0, 6))
        self.summary_line(inner, "Delivery fee", "at checkout", MUTED)
        divider(inner, 12)
        self.summary_line(inner, "Estimated total", f"{money(subtotal - save)} + fee", INK, 16, True)
        label(inner, "The best available offer is applied automatically.", 12, color=MUTED,
              wraplength=280).pack(anchor="w", pady=(10, 0))
        accent_button(inner, "Proceed to checkout  →", self.show_checkout).pack(fill="x", side="bottom")

    def cart_change(self, iid, qty, name):
        if qty > MAX_QTY:
            self.toast(f"You can add up to {MAX_QTY} of an item.", ERROR)
            return
        gui_set_quantity(self.uid, iid, qty)
        self.show_cart()
        self.toast(f"{name} removed from cart" if qty == 0 else f"{name} quantity updated to {qty}")

    def summary_line(self, parent, left, right, color=INK, size=14, bold=False):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=3)
        label(row, left, size, bold, color=INK if color == FOREST else color).pack(side="left")
        label(row, right, size, bold, color=color).pack(side="right")
        return row

    def empty_state(self, parent, title, text, button_text, command):
        box = ctk.CTkFrame(parent, fg_color="transparent")
        box.place(relx=0.5, rely=0.42, anchor="center")
        circle(box, 84, SURFACE_ALT, "", MUTED, F(12)).pack()
        label(box, title, 24, True, True, anchor="center").pack(pady=(18, 4))
        label(box, text, 14, color=MUTED, anchor="center").pack(pady=(0, 20))
        primary_button(box, button_text, command, width=220).pack()

    # ================================================================ CHECKOUT
    def show_checkout(self):
        rows = gui_cart(self.uid)
        if not rows:
            self.toast("Your cart is empty.", ERROR)
            self.show_cart()
            return
        self.go("checkout")
        rest = gui_cart_restaurant(self.uid)
        subtotal = round(sum(float(r[4]) for r in rows), 2)
        disc, save = apply_best_discount(subtotal)       # original discount logic
        fee = random.randint(20, 50)                       # same rule as original checkout()
        final = round(subtotal - save + fee, 2)
        self.co = dict(rows=rows, rest=rest, subtotal=subtotal, disc=disc, save=save, fee=fee, final=final)

        page = ctk.CTkFrame(self.content, fg_color="transparent")
        page.pack(fill="both", expand=True, padx=36, pady=(18, 24))
        ghost_button(page, "←  Back to cart", self.show_cart, border_width=0, width=140,
                     height=32, anchor="w").pack(anchor="w")
        label(page, "Checkout", 30, True, True).pack(anchor="w", pady=(4, 14))

        cols = ctk.CTkFrame(page, fg_color="transparent")
        cols.pack(fill="both", expand=True)

        # ---------- right: order summary
        side = card(cols, width=360)
        side.pack(side="right", fill="y", padx=(18, 0))
        side.pack_propagate(False)
        s = ctk.CTkFrame(side, fg_color="transparent")
        s.pack(fill="both", expand=True, padx=24, pady=22)
        label(s, "Order summary", 20, True, True).pack(anchor="w")
        label(s, rest[1], 13, color=MUTED).pack(anchor="w", pady=(0, 8))
        divider(s, 6)
        for r in rows[:5]:
            line = ctk.CTkFrame(s, fg_color="transparent")
            line.pack(fill="x", pady=2)
            label(line, f"{r[2]} × {r[1]}", 13, color=MUTED, wraplength=220).pack(side="left")
            label(line, money(r[4]), 13, color=MUTED).pack(side="right")
        if len(rows) > 5:
            label(s, f"+ {len(rows) - 5} more item(s)", 12, color=MUTED).pack(anchor="w")
        divider(s, 10)
        self.summary_line(s, "Subtotal", money(subtotal))
        self.summary_line(s, "Discount", f"− {money(save)}", FOREST)
        label(s, disc or "No offer applicable", 12, color=FOREST if disc else MUTED,
              wraplength=300).pack(anchor="w", pady=(0, 4))
        self.summary_line(s, "Delivery fee", money(fee))
        divider(s, 10)
        self.summary_line(s, "To pay", money(final), INK, 20, True)

        self.pay_error = label(s, "", 13, color=ERROR, wraplength=300)
        self.place_btn = accent_button(s, f"Place order  ·  {money(final)}", self.validate_and_confirm, height=48)
        self.place_btn.pack(fill="x", side="bottom")
        self.pay_error.pack(side="bottom", anchor="w", pady=(0, 8))

        # ---------- left: delivery + payment
        left = ctk.CTkScrollableFrame(cols, fg_color="transparent", scrollbar_button_color=BORDER)
        left.pack(side="left", fill="both", expand=True)

        d = card(left)
        d.pack(fill="x", pady=(0, 14), padx=(0, 4))
        di = ctk.CTkFrame(d, fg_color="transparent")
        di.pack(fill="x", padx=24, pady=20)
        label(di, "Deliver to", 17, True).pack(anchor="w", pady=(0, 6))
        name, mobile, address = self.user
        label(di, f"{name}  ·  +91 {mobile}", 15, True).pack(anchor="w")
        label(di, address, 13, color=MUTED, wraplength=520).pack(anchor="w")

        p = card(left)
        p.pack(fill="x", padx=(0, 4))
        pi = ctk.CTkFrame(p, fg_color="transparent")
        pi.pack(fill="x", padx=24, pady=20)
        label(pi, "Payment method", 17, True).pack(anchor="w")
        label(pi, "Simulated payment for this project — no real money is charged. "
                  "Please don't enter real card details.", 12, color=TERRA, wraplength=470).pack(anchor="w", pady=(2, 12))

        self.pay_var = tk.StringVar(value="upi")
        self.pay_cards = {}
        options = (("upi", "UPI", "Pay using any UPI ID"),
                   ("card", "Debit / Credit Card", "Visa, Mastercard, RuPay"),
                   ("cod", "Cash on Delivery", "Pay when your order arrives"))
        for key, title, sub in options:
            oc = ctk.CTkFrame(pi, fg_color=SURFACE, corner_radius=10, border_width=1, border_color=BORDER)
            oc.pack(fill="x", pady=4)
            rb = ctk.CTkRadioButton(oc, text="", variable=self.pay_var, value=key, width=24,
                                    fg_color=FOREST, hover_color=FOREST_HOVER, border_color=MUTED,
                                    command=self.render_pay_form)
            rb.pack(side="left", padx=(16, 4), pady=10)
            txt = ctk.CTkFrame(oc, fg_color="transparent")
            txt.pack(side="left", pady=7)
            label(txt, title, 14, True).pack(anchor="w")
            label(txt, sub, 12, color=MUTED).pack(anchor="w")
            bind_click(oc, lambda k=key: (self.pay_var.set(k), self.render_pay_form()))
            self.pay_cards[key] = oc

        self.pay_form = ctk.CTkFrame(pi, fg_color="transparent")
        self.pay_form.pack(fill="x", pady=(12, 0))
        self.pay_inputs = {}
        self.render_pay_form()

    def render_pay_form(self):
        method = self.pay_var.get()
        for k, oc in self.pay_cards.items():
            oc.configure(border_color=FOREST if k == method else BORDER,
                         fg_color=FOREST_SOFT if k == method else SURFACE,
                         border_width=2 if k == method else 1)
        self.clear(self.pay_form)
        self.pay_inputs = {}
        self.pay_error.configure(text="")
        f = self.pay_form
        if method == "upi":
            label(f, "UPI ID", 12, True, color=MUTED).pack(anchor="w", pady=(0, 4))
            self.pay_inputs["upi"] = entry(f, "e.g. yourname@okaxis")
            self.pay_inputs["upi"].pack(fill="x")
        elif method == "card":
            label(f, "Card number (demo)", 12, True, color=MUTED).pack(anchor="w", pady=(0, 4))
            self.pay_inputs["number"] = entry(f, "16-digit card number, e.g. 4111 1111 1111 1111")
            self.pay_inputs["number"].pack(fill="x")
            row = ctk.CTkFrame(f, fg_color="transparent")
            row.pack(fill="x", pady=(10, 0))
            a = ctk.CTkFrame(row, fg_color="transparent")
            a.pack(side="left", fill="x", expand=True, padx=(0, 8))
            b = ctk.CTkFrame(row, fg_color="transparent")
            b.pack(side="left", fill="x", expand=True, padx=(8, 0))
            label(a, "Expiry (MM/YY)", 12, True, color=MUTED).pack(anchor="w", pady=(0, 4))
            self.pay_inputs["expiry"] = entry(a, "MM/YY")
            self.pay_inputs["expiry"].pack(fill="x")
            label(b, "CVV", 12, True, color=MUTED).pack(anchor="w", pady=(0, 4))
            self.pay_inputs["cvv"] = entry(b, "3 digits", show="•")
            self.pay_inputs["cvv"].pack(fill="x")
        else:
            box = ctk.CTkFrame(f, fg_color=SURFACE_ALT, corner_radius=10)
            box.pack(fill="x")
            label(box, f"Please keep {money(self.co['final'])} ready when your order arrives.", 14,
                  wraplength=520).pack(anchor="w", padx=16, pady=14)
        for e in self.pay_inputs.values():
            e.bind("<Return>", lambda ev: self.validate_and_confirm())

    def validate_and_confirm(self):
        method = self.pay_var.get()
        err = None
        if method == "upi":
            upi = self.pay_inputs["upi"].get().strip()
            if not re.fullmatch(r"[A-Za-z0-9._\-]{2,64}@[A-Za-z][A-Za-z0-9]{1,31}", upi):
                err = "Enter a valid UPI ID, like yourname@okaxis."
            pay_text = f"UPI ({upi})"
        elif method == "card":
            number = re.sub(r"[\s-]", "", self.pay_inputs["number"].get())
            expiry = self.pay_inputs["expiry"].get().strip()
            cvv = self.pay_inputs["cvv"].get().strip()
            m = re.fullmatch(r"(0[1-9]|1[0-2])/(\d{2})", expiry)
            now = datetime.now()
            if not (number.isdigit() and len(number) == 16):
                err = "Card number must have 16 digits."
            elif not m:
                err = "Enter the expiry as MM/YY, e.g. 08/28."
            elif (2000 + int(m.group(2)), int(m.group(1))) < (now.year, now.month):
                err = "This card has expired. Use a future expiry date."
            elif not (cvv.isdigit() and len(cvv) == 3):
                err = "CVV must be 3 digits."
            pay_text = f"Card ending {number[-4:]}" if number else "Card"
        else:
            pay_text = "Cash on Delivery"

        if err:
            self.pay_error.configure(text=err)
            return
        self.pay_error.configure(text="")
        c = self.co
        n_items = sum(int(r[2]) for r in c["rows"])
        verb = "Pay" if method != "cod" else "Pay on delivery:"
        Dialog(self, "Confirm your order",
               f"{verb} {money(c['final'])} via {pay_text} for {n_items} item{'s' if n_items != 1 else ''} "
               f"from {c['rest'][1]}?\n\nDelivering to: {self.user[2]}",
               "Confirm & place order", lambda: self.place_order(pay_text),
               cancel_text="Go back",
               busy_text="Processing your payment..." if method != "cod" else "Placing your order...")

    def place_order(self, pay_text):
        c = self.co
        if not gui_cart(self.uid):
            self.toast("Your cart is empty.", ERROR)
            self.show_cart()
            return
        eta = random.randint(30, 60)                       # same rule as original checkout()
        order_id = gui_place_order(self.uid, c["rest"][1], c["subtotal"], c["save"], c["final"], eta)
        self.last_order = dict(id=order_id, rest=c["rest"][1], final=c["final"], save=c["save"],
                               eta=eta, pay=pay_text, at=datetime.now())
        self.show_success()

    # ================================================================ SUCCESS
    def show_success(self):
        self.go("success")
        o = self.last_order
        wrap = ctk.CTkFrame(self.content, fg_color="transparent")
        wrap.place(relx=0.5, rely=0.5, anchor="center")
        box = card(wrap, width=560)
        box.pack()
        inner = ctk.CTkFrame(box, fg_color="transparent")
        inner.pack(padx=44, pady=34)

        circle(inner, 76, FOREST, "✓", CREAM, F(34, True)).pack()
        label(inner, "Order placed successfully!", 26, True, True, anchor="center").pack(pady=(16, 2))
        arrive = (o["at"] + timedelta(minutes=o["eta"])).strftime("%I:%M %p").lstrip("0")
        label(inner, f"Arriving in {o['eta']} minutes  ·  by {arrive}", 15, color=TERRA,
              anchor="center").pack()

        grid = ctk.CTkFrame(inner, fg_color=SURFACE_ALT, corner_radius=12)
        grid.pack(fill="x", pady=(22, 14))
        facts = (("Order ID", f"#{o['id']}"), ("Restaurant", o["rest"]),
                 ("Amount", money(o["final"])), ("Payment", o["pay"]))
        for i, (k, v) in enumerate(facts):
            cell = ctk.CTkFrame(grid, fg_color="transparent")
            cell.grid(row=i // 2, column=i % 2, sticky="w", padx=20, pady=10)
            label(cell, k.upper(), 11, True, color=MUTED).pack(anchor="w")
            label(cell, v, 15, True, wraplength=200).pack(anchor="w")
        grid.grid_columnconfigure((0, 1), weight=1)
        if o["save"] > 0:
            label(inner, f"You saved {money(o['save'])} on this order.", 13, color=FOREST,
                  anchor="center").pack(pady=(0, 10))

        d = ctk.CTkFrame(inner, fg_color="transparent")
        d.pack(fill="x")
        label(d, "DELIVERY DETAILS", 11, True, color=MUTED).pack(anchor="w")
        name, mobile, address = self.user
        label(d, f"{name}  ·  +91 {mobile}", 14, True).pack(anchor="w", pady=(4, 0))
        label(d, address, 13, color=MUTED, wraplength=460).pack(anchor="w")

        btns = ctk.CTkFrame(inner, fg_color="transparent")
        btns.pack(fill="x", pady=(24, 0))
        primary_button(btns, "Back to home", self.show_home, width=225).pack(side="left")
        ghost_button(btns, "View my orders", self.show_orders, width=225, height=44).pack(side="right")

    # ================================================================ ORDERS
    def show_orders(self):
        self.go("orders")
        orders = gui_orders(self.uid)
        page = ctk.CTkFrame(self.content, fg_color="transparent")
        page.pack(fill="both", expand=True, padx=36, pady=(26, 24))

        if not orders:
            self.empty_state(page, "No orders yet", "Your past orders will show up here.",
                             "Start ordering", self.show_home)
            return

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.pack(fill="x", pady=(0, 16))
        label(head, "My orders", 30, True, True).pack(side="left")
        total_saved = sum(float(o[3] or 0) for o in orders)
        label(head, f"{len(orders)} order{'s' if len(orders) != 1 else ''}  ·  {money(total_saved)} saved with offers",
              14, color=MUTED).pack(side="right", pady=(12, 0))

        box = card(page)
        box.pack(fill="both", expand=True)
        widths = (110, 0, 210, 120, 110, 120)
        titles = ("ORDER ID", "RESTAURANT", "ORDERED ON", "ITEM TOTAL", "SAVED", "PAID")

        def row_cells(parent, values, size, bold_last=False, header=False):
            for i, (val, w) in enumerate(zip(values, widths)):
                anchor = "e" if i >= 3 else "w"
                kw = dict(width=w) if w else {}
                lab = label(parent, val, 11 if header else size, header or (bold_last and i in (0, 5)),
                            color=MUTED if header else (FOREST if i == 4 and not header else INK),
                            anchor=anchor, **kw)
                lab.grid(row=0, column=i, sticky="ew", padx=6)
            parent.grid_columnconfigure(1, weight=1)

        lst = ctk.CTkScrollableFrame(box, fg_color="transparent", scrollbar_button_color=BORDER)
        lst.pack(fill="both", expand=True, padx=12, pady=12)
        hdr = ctk.CTkFrame(lst, fg_color="transparent")
        hdr.pack(fill="x", padx=12, pady=(6, 8))
        row_cells(hdr, titles, 11, header=True)
        for oid, rest, total, disc, final, at, eta in orders:
            ctk.CTkFrame(lst, height=1, fg_color=BORDER).pack(fill="x", padx=12)
            r = ctk.CTkFrame(lst, fg_color="transparent")
            r.pack(fill="x", padx=12, pady=12)
            when = at.strftime("%d %b %Y, %I:%M %p") if hasattr(at, "strftime") else str(at)
            row_cells(r, (f"#{oid}", rest, when, money(total), f"− {money(disc or 0)}", money(final)),
                      14, bold_last=True)


# ============================================================================
#  Start-up
# ============================================================================

def show_startup_error(title, detail):
    ctk.set_appearance_mode("light")
    win = ctk.CTk()
    win.title("TROPHIX — cannot start")
    win.configure(fg_color=BG)
    win.geometry("620x380")
    box = ctk.CTkFrame(win, fg_color=SURFACE, corner_radius=14, border_width=1, border_color=BORDER)
    box.pack(fill="both", expand=True, padx=24, pady=24)
    ctk.CTkLabel(box, text=title, font=("Georgia", 22, "bold"), text_color=ERROR).pack(anchor="w", padx=24, pady=(22, 8))
    ctk.CTkLabel(box, text=detail, font=("Helvetica", 13), text_color=INK, justify="left",
                 wraplength=540, anchor="w").pack(anchor="w", padx=24)
    ctk.CTkButton(box, text="Close", command=win.destroy, fg_color=FOREST, hover_color=FOREST_HOVER,
                  width=120, height=40).pack(anchor="e", padx=24, pady=22, side="bottom")
    win.mainloop()


def main():
    if DB_IMPORT_ERROR is not None:
        print("Could not connect to MySQL:", DB_IMPORT_ERROR, file=sys.stderr)
        show_startup_error(
            "Could not connect to MySQL",
            f"{DB_IMPORT_ERROR}\n\nCheck that:\n"
            "  • the MySQL server is running\n"
            "  • the user/password in database.py match your MySQL login\n"
            "  • mysql-connector-python is installed (pip install mysql-connector-python)")
        return
    try:
        gui_safe_startup()
    except Exception as exc:
        print("Startup failed:", exc, file=sys.stderr)
        show_startup_error("Database setup problem", str(exc))
        return

    ctk.set_appearance_mode("light")
    app = TrophixApp()
    app.mainloop()


if __name__ == "__main__":
    main()
