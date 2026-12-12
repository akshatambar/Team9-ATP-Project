# Team9-ATP-Project
# Plateful

An online food ordering system written in Python, with a MySQL database and a desktop interface.

A customer signs up or logs in with a mobile number, browses restaurants, builds a cart, and sees a bill with the best available discount applied automatically. They then pay (simulated) and the order is saved. Past orders can be viewed at any time.

## Features

- Login and sign-up with a 10-digit mobile number
- 11 restaurants with full menus, descriptions, prices and ratings
- Restaurant search by name, cuisine or area
- Cart: add items, change quantities, remove items, clear the cart
- Best-offer discount picked automatically (see below)
- Checkout with UPI, Debit/Credit Card or Cash on Delivery (all simulated)
- Order confirmation, order ID, estimated delivery time and delivery details
- Order history per user
- Input validation with clear error messages
- Everything stored in MySQL, so data survives restarts

## Project structure

| File | Purpose |
|---|---|
| `database.py` | MySQL connection, table creation, restaurant and menu data, default offers |
| `cart.py` | Cart display, add and remove items, table printing |
| `checkout.py` | Best-discount algorithm, bill, payment choice, saving orders, order history |
| `main.py` | Terminal (text-based) version of the app |
| `gui.py` | Graphical version, built with CustomTkinter |
| `requirements.txt` | Python dependencies |

`gui.py` imports the other modules and works on the same database. It reuses the shared connection, `view_cart()` and `apply_best_discount()`. Where the terminal functions rely on `input()` and `print()`, `gui.py` has small matching functions that run the same SQL on the same tables.

## Requirements

- Python 3.9 or newer, with Tkinter (included with the standard Windows and macOS installers)
- MySQL Server (8.x recommended) running on `localhost`
- Python packages: `customtkinter` and `mysql-connector-python`

## Setup

1. **Install the packages**

   ```
   pip install -r requirements.txt
   ```

2. **Start MySQL** and make sure the login in `database.py` matches your server:

   ```python
   con = mysql.connector.connect(host="localhost", user="root", password="root")
   ```

   Change the `password` value if your MySQL root password is different.

3. **Run the app**

   ```
   python gui.py
   ```

   The database `project` and all tables are created automatically on first run, and filled with restaurants, menus and offers.

To use the text version instead, run `python main.py`.

## How the discount works

Offers are stored in the `discounts` table:

| Offer | Minimum order | Maximum saving |
|---|---|---|
| 50% off | ₹500 | ₹100 |
| 25% off | ₹200 | ₹75 |
| 20% off | ₹400 | ₹150 |
| 10% off | ₹100 | ₹35 |
| 5% off | none | none |

`apply_best_discount()` in `checkout.py` goes through every offer once. It skips offers the order is too small for, works out each saving, applies the cap, and keeps the largest.

Example, an order of ₹440: the 50% offer is not eligible, 25% is capped at ₹75, **20% gives ₹88 (best)**, 10% is capped at ₹35 and 5% gives ₹22.

Final bill = subtotal − discount + delivery fee.

## Database

Database name: `project`

| Table | Contents |
|---|---|
| `restaurants` | name, location, cuisine, delivery time, rating |
| `menu_items` | restaurant, item name, price, description, rating |
| `users` | name, mobile (unique), address |
| `discounts` | description, minimum order, percent off, maximum saving |
| `cart` | user, item, quantity |
| `orders` | user, restaurant, total, discount, final amount, order time, delivery minutes |

## Quick demo

1. Sign up with any name, a 10-digit mobile number and an address.
2. Open a restaurant and press **ADD** on a few dishes. The side panel shows the subtotal and your saving.
3. Open **Cart**, change a quantity, then **Proceed to checkout**.
4. Choose a payment method and place the order.
5. Open **My Orders** to see it listed.

Demo payment values (checked for format only, never stored):

- UPI: `aarav@okaxis`
- Card: `4111 1111 1111 1111`, expiry `08/29`, CVV `123`

## Edge cases handled

- Invalid mobile number or a number that is already registered
- Wrong UPI ID, bad card number or expired card
- Empty cart at checkout
- Adding items from a second restaurant (the app asks before clearing the cart, since one order is from one restaurant)
- Quantity limit of 20 per item

## Simplifications

- Payments are simulated. No real payment is made and no payment details are stored.
- Delivery fee (₹20 to ₹50) and delivery time (30 to 60 minutes) are random.
- Login uses a mobile number only, with no password or OTP.
- Built for a single user at a time on one computer.

## Notes

- Running `main.py` (the terminal version) resets the `orders`, `cart` and `discounts` tables on start, so order history is cleared. `gui.py` does not do this when orders or cart items already exist.
- Do not commit real database passwords to a shared repository.

## Possible improvements

Real payment gateway, password or OTP login, distance-based delivery fees, live order tracking, and a restaurant-side view.
