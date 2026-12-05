import random
from datetime import datetime
from database import con, cursor
from cart import print_table, view_cart


# finds the discount that gives the highest savings for the current subtotal
def apply_best_discount(total):
    cursor.execute("SELECT description, min_order, pct_off, max_off FROM discounts")
    best_desc = None
    max_saving = 0.0

    for desc, min_order, pct_off, max_off in cursor.fetchall():
        if total >= float(min_order):
            saving = total * (float(pct_off) / 100.0)
            if max_off is not None and saving > float(max_off):
                saving = float(max_off)
            if saving > max_saving:
                max_saving = saving
                best_desc = desc
    return best_desc, round(max_saving, 2)


# shows past orders placed by the user
def view_orders(uid):
    cursor.execute("SELECT order_id, restaurant, final_amt, order_time FROM orders WHERE user_id=%s", (uid,))
    rows = cursor.fetchall()
    if not rows:
        print("\nNo orders at the moment!\n")
        return
    print("\n--- Your Orders ---")
    print_table(rows, ["Order ID", "Restaurant", "Final Amount", "Order Time"])


# calculates final bill, handles payment, saves the order, and clears the cart
def checkout(uid, rid):
    cart = view_cart(uid)
    if not cart:
        return

    cursor.execute("SELECT name FROM restaurants WHERE restaurant_id=%s", (rid,))
    rest_name = cursor.fetchone()[0]

    subtotal = sum(float(r[-1]) for r in cart)
    disc, save = apply_best_discount(subtotal)
    fee = random.randint(20, 50)
    final = round(subtotal - save + fee, 2)

    print("--- Order Summary ---")
    print(f"Subtotal    : Rs.{subtotal}")
    print(f"Discount    : {disc or 'None'} (-Rs.{save})")
    print(f"Delivery Fee: Rs.{fee}")
    print(f"Final Amount: Rs.{final}\n")

    if input("Confirm order? (y/n): ").lower().strip() != "y":
        print("Order cancelled.")
        return

    print("\nChoose Payment Method:")
    print("1. UPI\n2. Debit/Credit Card\n3. Cash on Delivery\n4. Cancel")
    choice = input("Enter your choice (1-4): ").strip()

    if choice == "1":
        upi_id = input("Enter UPI ID: ").strip()
        print(f"UPI Payment via {upi_id} successful!")
    elif choice == "2":
        input("Enter Card Number: ")
        input("Enter Expiry (MM/YY): ")
        input("Enter CVV: ")
        print("Card Payment successful!")
    elif choice == "3":
        print(f"Cash on Delivery selected. Please keep Rs.{final} ready.")
    else:
        print("Payment cancelled.")
        return

    eta = random.randint(30, 60)
    cursor.execute("""
        INSERT INTO orders (user_id, restaurant, total_amt, discount_amt, final_amt, order_time, delivery_time)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """, (uid, rest_name, subtotal, save, final, datetime.now(), eta))
    cursor.execute("DELETE FROM cart WHERE user_id=%s", (uid,))
    con.commit()

    cursor.execute("SELECT name, mobile, address FROM users WHERE user_id=%s", (uid,))
    user = cursor.fetchone()

    print(f"\nOrder placed successfully! Arriving in {eta} minutes.")
    print("--- Delivery Details ---")
    print(f"Name   : {user[0]}")
    print(f"Mobile : {user[1]}")
    print(f"Address: {user[2]}")
    print("Thank you for ordering with Trophix!\n")