import heapq
import time
import random
import tkinter as tk
from tkinter import ttk, messagebox
from dataclasses import dataclass
from collections import deque, defaultdict
import threading



@dataclass
class Order:
    order_id: str
    trader_id: str
    side: str  # 'bid' or 'ask'
    price: float
    quantity: float  # original order size
    remaining: float  # unfilled quantity


@dataclass
class Trade:
    price: float
    quantity: float
    buy_order_id: str
    sell_order_id: str
    timestamp: float


class OrderBook:
    def __init__(self):
        self.orders = {}  
        self.bids_heap = []  # maxheap of bid prices (negated)
        self.asks_heap = []  # minheap of ask prices
        self.bids_levels = defaultdict(deque)  # deque of Orders
        self.asks_levels = defaultdict(deque)  # deque of Orders
        self.trades = []  # list of all executed trades
        self._order_counter = 0

    def next_id(self, prefix="ORD"):
        #Generate unique order ID
        self._order_counter += 1
        return f"{prefix}-{self._order_counter:04d}"

    def add_order(self, order_id, trader_id, side, price, quantity):
        #Add passive order to the book
        order = Order(order_id, trader_id, side, price, quantity, quantity)
        self.orders[order_id] = order
        if side == "bid":
            heapq.heappush(self.bids_heap, -price)  # negate for max-heap
            self.bids_levels[price].append(order)
        else:
            heapq.heappush(self.asks_heap, price)
            self.asks_levels[price].append(order)

    def cancel_order(self, order_id):
        #Cancel order (lazy deletion)
        if order_id not in self.orders:
            return None
        order = self.orders[order_id]
        order.remaining = 0  # mark as cancelled
        del self.orders[order_id]
        return order

    def modify_order(self, order_id, new_price, new_quantity):
        #Modify existing order (cancel and replace)
        if order_id not in self.orders:
            return None
        old_order = self.orders[order_id]
        self.cancel_order(order_id)
        self.add_order(order_id, old_order.trader_id, old_order.side, new_price, new_quantity)

    def get_best_bid(self):
        #Get highest bid price (with lazy cleanup)
        while self.bids_heap:
            best_price = -self.bids_heap[0]
            level = self.bids_levels[best_price]
            while level and level[0].remaining == 0:  # skip cancelled orders
                level.popleft()
            if level:
                return best_price
            heapq.heappop(self.bids_heap)
        return None

    def get_best_ask(self):
        #Get lowest ask price (with lazy cleanup)
        while self.asks_heap:
            best_price = self.asks_heap[0]
            level = self.asks_levels[best_price]
            while level and level[0].remaining == 0:  # skip cancelled orders
                level.popleft()
            if level:
                return best_price
            heapq.heappop(self.asks_heap)
        return None

    def market_sell(self, order_id, quantity):
        #Execute market sell order
        new_trades = []
        remaining = quantity
        while remaining > 0 and self.bids_heap:
            best_price = -self.bids_heap[0]
            level = self.bids_levels[best_price]
            while level and level[0].remaining == 0:
                level.popleft()
            if not level:
                heapq.heappop(self.bids_heap)
                continue
            order = level[0]
            if remaining >= order.remaining:
                fill_qty = order.remaining
                remaining -= order.remaining
                order.remaining = 0
                level.popleft()
            else:
                fill_qty = remaining
                order.remaining -= remaining
                remaining = 0
            trade = Trade(best_price, fill_qty, order.order_id, order_id, time.time())
            self.trades.append(trade)
            new_trades.append(trade)
        return new_trades

    def market_buy(self, order_id, quantity):
        #Execute market buy order 
        new_trades = []
        remaining = quantity
        while remaining > 0 and self.asks_heap:
            best_price = self.asks_heap[0]
            level = self.asks_levels[best_price]
            while level and level[0].remaining == 0:
                level.popleft()
            if not level:
                heapq.heappop(self.asks_heap)
                continue
            order = level[0]
            if remaining >= order.remaining:
                fill_qty = order.remaining
                remaining -= order.remaining
                order.remaining = 0
                level.popleft()
            else:
                fill_qty = remaining
                order.remaining -= remaining
                remaining = 0
            trade = Trade(best_price, fill_qty, order_id, order.order_id, time.time())
            self.trades.append(trade)
            new_trades.append(trade)
        return new_trades

    def add_limit_order(self, order_id, trader_id, side, price, quantity):
        #Add limit order (match what crosses, rest goes in book)
        new_trades = []
        remaining = quantity

        if side == "bid":  # try to match with asks
            while remaining > 0 and self.asks_heap and self.asks_heap[0] <= price:
                best_price = self.asks_heap[0]
                level = self.asks_levels[best_price]
                while level and level[0].remaining == 0:
                    level.popleft()
                if not level:
                    heapq.heappop(self.asks_heap)
                    continue
                order = level[0]
                if remaining >= order.remaining:
                    fill_qty = order.remaining
                    remaining -= order.remaining
                    order.remaining = 0
                    level.popleft()
                else:
                    fill_qty = remaining
                    order.remaining -= remaining
                    remaining = 0
                trade = Trade(best_price, fill_qty, order_id, order.order_id, time.time())
                self.trades.append(trade)
                new_trades.append(trade)
        else:  # ask side - try to match with bids
            while remaining > 0 and self.bids_heap and -self.bids_heap[0] >= price:
                best_price = -self.bids_heap[0]
                level = self.bids_levels[best_price]
                while level and level[0].remaining == 0:
                    level.popleft()
                if not level:
                    heapq.heappop(self.bids_heap)
                    continue
                order = level[0]
                if remaining >= order.remaining:
                    fill_qty = order.remaining
                    remaining -= order.remaining
                    order.remaining = 0
                    level.popleft()
                else:
                    fill_qty = remaining
                    order.remaining -= remaining
                    remaining = 0
                trade = Trade(best_price, fill_qty, order.order_id, order_id, time.time())
                self.trades.append(trade)
                new_trades.append(trade)

        if remaining > 0:  # unfilled portion becomes passive order
            self.add_order(order_id, trader_id, side, price, remaining)

        return new_trades

    def get_book_snapshot(self, depth=12):
        #Get current order book state for display
        asks = []
        seen = set()
        temp = list(self.asks_heap)
        heapq.heapify(temp)
        while temp and len(asks) < depth:
            price = heapq.heappop(temp)
            if price in seen:
                continue
            seen.add(price)
            level = self.asks_levels[price]
            total = sum(o.remaining for o in level if o.remaining > 0)
            count = sum(1 for o in level if o.remaining > 0)
            order_ids = [o.order_id for o in level if o.remaining > 0]
            if total > 0:
                asks.append((price, total, count, order_ids))

        bids = []
        seen = set()
        temp = list(self.bids_heap)
        heapq.heapify(temp)
        while temp and len(bids) < depth:
            neg = heapq.heappop(temp)
            price = -neg
            if price in seen:
                continue
            seen.add(price)
            level = self.bids_levels[price]
            total = sum(o.remaining for o in level if o.remaining > 0)
            count = sum(1 for o in level if o.remaining > 0)
            order_ids = [o.order_id for o in level if o.remaining > 0]
            if total > 0:
                bids.append((price, total, count, order_ids))

        return list(reversed(asks)), bids



class OrderBookGUI:
    """Tkinter GUI for order book visualization"""
    def __init__(self, root):
        self.root = root
        self.root.title("Order Book Visualizer")
        self.root.configure(bg="#0d1117")
        self.root.geometry("1100x820")

        self.book = OrderBook()
        self.log_messages = []
        self.auto_running = False

        self._build_ui()
        self._seed_book()
        self._refresh_display()


    def _build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")

        # Configure dark theme styles
        style.configure("Dark.TFrame", background="#0d1117")
        style.configure("Dark.TLabel", background="#0d1117", foreground="#c9d1d9", font=("Consolas", 10))
        style.configure("Title.TLabel", background="#0d1117", foreground="#58a6ff", font=("Consolas", 14, "bold"))
        style.configure("Header.TLabel", background="#161b22", foreground="#8b949e", font=("Consolas", 9, "bold"))
        style.configure("Spread.TLabel", background="#0d1117", foreground="#f0c674", font=("Consolas", 11, "bold"))
        style.configure("Stats.TLabel", background="#0d1117", foreground="#8b949e", font=("Consolas", 9))

        style.configure("Dark.TButton", background="#21262d", foreground="#c9d1d9", font=("Consolas", 9),
                        borderwidth=1, relief="solid", padding=(8, 4))
        style.map("Dark.TButton",
                  background=[("active", "#30363d"), ("pressed", "#484f58")],
                  foreground=[("active", "#ffffff")])

        style.configure("Buy.TButton", background="#1a4d2e", foreground="#3fb950", font=("Consolas", 9, "bold"),
                        borderwidth=1, relief="solid", padding=(8, 4))
        style.map("Buy.TButton",
                  background=[("active", "#238636"), ("pressed", "#2ea043")])

        style.configure("Sell.TButton", background="#4d1a1a", foreground="#f85149", font=("Consolas", 9, "bold"),
                        borderwidth=1, relief="solid", padding=(8, 4))
        style.map("Sell.TButton",
                  background=[("active", "#da3633"), ("pressed", "#f85149")])

        style.configure("Auto.TButton", background="#1a3a4d", foreground="#58a6ff", font=("Consolas", 9, "bold"),
                        borderwidth=1, relief="solid", padding=(8, 4))
        style.map("Auto.TButton",
                  background=[("active", "#1f6feb"), ("pressed", "#388bfd")])

        # Main container
        main = ttk.Frame(root, style="Dark.TFrame")
        main.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # Title
        ttk.Label(main, text="ORDER BOOK — BTC/USD", style="Title.TLabel").pack(pady=(0, 10))

        # Top section: book + controls
        top = ttk.Frame(main, style="Dark.TFrame")
        top.pack(fill=tk.BOTH, expand=True)

        # Left: Order book display
        book_frame = ttk.Frame(top, style="Dark.TFrame")
        book_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))

        # Book header
        hdr = ttk.Frame(book_frame, style="Dark.TFrame")
        hdr.pack(fill=tk.X)
        ttk.Label(hdr, text="  PRICE", style="Header.TLabel", width=14, anchor="e").pack(side=tk.LEFT)
        ttk.Label(hdr, text="QTY", style="Header.TLabel", width=10, anchor="e").pack(side=tk.LEFT)
        ttk.Label(hdr, text="ORDERS", style="Header.TLabel", width=8, anchor="e").pack(side=tk.LEFT)
        ttk.Label(hdr, text="  DEPTH", style="Header.TLabel", width=30, anchor="w").pack(side=tk.LEFT)

        # Ask side
        self.ask_frame = ttk.Frame(book_frame, style="Dark.TFrame")
        self.ask_frame.pack(fill=tk.X, pady=(2, 0))

        # Spread
        self.spread_label = ttk.Label(book_frame, text="", style="Spread.TLabel")
        self.spread_label.pack(fill=tk.X, pady=4)

        # Bid side
        self.bid_frame = ttk.Frame(book_frame, style="Dark.TFrame")
        self.bid_frame.pack(fill=tk.X, pady=(0, 2))

        # Right: Controls + Log
        right = ttk.Frame(top, style="Dark.TFrame", width=350)
        right.pack(side=tk.RIGHT, fill=tk.Y)
        right.pack_propagate(False)

        # Manual controls
        ctrl_label = ttk.Label(right, text="─── MANUAL CONTROLS ───", style="Header.TLabel")
        ctrl_label.pack(pady=(0, 8))

        # Order type
        type_frame = ttk.Frame(right, style="Dark.TFrame")
        type_frame.pack(fill=tk.X, pady=2)
        ttk.Label(type_frame, text="Type:", style="Dark.TLabel", width=8).pack(side=tk.LEFT)
        self.order_type_var = tk.StringVar(value="limit")
        type_menu = ttk.Combobox(type_frame, textvariable=self.order_type_var,
                                 values=["limit", "market"], width=12, state="readonly",
                                 font=("Consolas", 9))
        type_menu.pack(side=tk.LEFT, padx=4)

        # Price input
        price_frame = ttk.Frame(right, style="Dark.TFrame")
        price_frame.pack(fill=tk.X, pady=2)
        ttk.Label(price_frame, text="Price:", style="Dark.TLabel", width=8).pack(side=tk.LEFT)
        self.price_var = tk.StringVar(value="50100")
        self.price_entry = tk.Entry(price_frame, textvariable=self.price_var, width=14,
                                    bg="#161b22", fg="#c9d1d9", insertbackground="#c9d1d9",
                                    font=("Consolas", 10), relief="solid", bd=1)
        self.price_entry.pack(side=tk.LEFT, padx=4)

        # Quantity input
        qty_frame = ttk.Frame(right, style="Dark.TFrame")
        qty_frame.pack(fill=tk.X, pady=2)
        ttk.Label(qty_frame, text="Qty:", style="Dark.TLabel", width=8).pack(side=tk.LEFT)
        self.qty_var = tk.StringVar(value="1.0")
        self.qty_entry = tk.Entry(qty_frame, textvariable=self.qty_var, width=14,
                                  bg="#161b22", fg="#c9d1d9", insertbackground="#c9d1d9",
                                  font=("Consolas", 10), relief="solid", bd=1)
        self.qty_entry.pack(side=tk.LEFT, padx=4)

        # Buy/Sell buttons
        btn_frame = ttk.Frame(right, style="Dark.TFrame")
        btn_frame.pack(fill=tk.X, pady=6)
        ttk.Button(btn_frame, text="BUY", style="Buy.TButton",
                   command=lambda: self._place_order("bid")).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        ttk.Button(btn_frame, text="SELL", style="Sell.TButton",
                   command=lambda: self._place_order("ask")).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        # Cancel input
        cancel_frame = ttk.Frame(right, style="Dark.TFrame")
        cancel_frame.pack(fill=tk.X, pady=2)
        ttk.Label(cancel_frame, text="Cancel:", style="Dark.TLabel", width=8).pack(side=tk.LEFT)
        self.cancel_var = tk.StringVar(value="")
        self.cancel_entry = tk.Entry(cancel_frame, textvariable=self.cancel_var, width=14,
                                     bg="#161b22", fg="#c9d1d9", insertbackground="#c9d1d9",
                                     font=("Consolas", 10), relief="solid", bd=1)
        self.cancel_entry.pack(side=tk.LEFT, padx=4)
        ttk.Button(cancel_frame, text="X", style="Dark.TButton", width=3,
                   command=self._cancel_order).pack(side=tk.LEFT, padx=2)

        # Separator
        ttk.Label(right, text="─── SIMULATION ───", style="Header.TLabel").pack(pady=(12, 8))

        # Auto-trade buttons
        auto_frame = ttk.Frame(right, style="Dark.TFrame")
        auto_frame.pack(fill=tk.X, pady=2)
        self.auto_btn = ttk.Button(auto_frame, text="▶ START AUTO-TRADE", style="Auto.TButton",
                                   command=self._toggle_auto)
        self.auto_btn.pack(fill=tk.X, padx=2)

        rand_frame = ttk.Frame(right, style="Dark.TFrame")
        rand_frame.pack(fill=tk.X, pady=4)
        ttk.Button(rand_frame, text="Random Buy", style="Buy.TButton",
                   command=lambda: self._random_order("bid")).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)
        ttk.Button(rand_frame, text="Random Sell", style="Sell.TButton",
                   command=lambda: self._random_order("ask")).pack(side=tk.LEFT, expand=True, fill=tk.X, padx=2)

        ttk.Button(right, text="Reset Book", style="Dark.TButton",
                   command=self._reset_book).pack(fill=tk.X, padx=2, pady=4)

        # Stats
        ttk.Label(right, text="─── STATISTICS ───", style="Header.TLabel").pack(pady=(12, 4))
        self.stats_label = ttk.Label(right, text="", style="Stats.TLabel", justify=tk.LEFT)
        self.stats_label.pack(fill=tk.X, padx=4)

        # Bottom: Trade log
        log_frame = ttk.Frame(main, style="Dark.TFrame")
        log_frame.pack(fill=tk.X, pady=(10, 0))

        ttk.Label(log_frame, text="─── TRADE LOG ───", style="Header.TLabel").pack(anchor="w")

        self.log_text = tk.Text(log_frame, height=8, bg="#0d1117", fg="#8b949e",
                                font=("Consolas", 9), relief="flat", bd=0,
                                selectbackground="#1f6feb", selectforeground="#ffffff")
        self.log_text.pack(fill=tk.X, pady=(4, 0))
        self.log_text.configure(state="disabled")

        # Tag configs for colored log entries
        self.log_text.tag_configure("buy", foreground="#3fb950")
        self.log_text.tag_configure("sell", foreground="#f85149")
        self.log_text.tag_configure("trade", foreground="#f0c674")
        self.log_text.tag_configure("cancel", foreground="#8b949e")
        self.log_text.tag_configure("info", foreground="#58a6ff")

    #  Book Display 
    def _refresh_display(self):
        asks, bids = self.book.get_book_snapshot(depth=10)

        max_qty = 1
        for _, qty, _, _ in asks + bids:
            if qty > max_qty:
                max_qty = qty

        # Clear frames
        for w in self.ask_frame.winfo_children():
            w.destroy()
        for w in self.bid_frame.winfo_children():
            w.destroy()

        # Draw asks 
        for price, qty, count, oids in asks:
            row = ttk.Frame(self.ask_frame, style="Dark.TFrame")
            row.pack(fill=tk.X, pady=1)

            bar_pct = qty / max_qty
            ids_str = ", ".join(oids[:3])
            if len(oids) > 3:
                ids_str += f" +{len(oids)-3}"

            price_lbl = tk.Label(row, text=f"${price:>10,.2f}", font=("Consolas", 10),
                                 bg="#0d1117", fg="#f85149", anchor="e", width=14)
            price_lbl.pack(side=tk.LEFT)

            qty_lbl = tk.Label(row, text=f"{qty:>8.2f}", font=("Consolas", 10),
                               bg="#0d1117", fg="#f85149", anchor="e", width=10)
            qty_lbl.pack(side=tk.LEFT)

            cnt_lbl = tk.Label(row, text=f"{count:>4}", font=("Consolas", 10),
                               bg="#0d1117", fg="#f85149", anchor="e", width=8)
            cnt_lbl.pack(side=tk.LEFT)

            # Depth bar
            bar_canvas = tk.Canvas(row, width=200, height=18, bg="#0d1117",
                                   highlightthickness=0)
            bar_canvas.pack(side=tk.LEFT, padx=(8, 0))
            bar_width = int(bar_pct * 190)
            bar_canvas.create_rectangle(0, 2, bar_width, 16, fill="#3d1a1a", outline="")
            bar_canvas.create_text(bar_width + 4, 9, text=ids_str, fill="#6e4040",
                                   font=("Consolas", 7), anchor="w")

        # Spread
        best_bid = self.book.get_best_bid()
        best_ask = self.book.get_best_ask()
        if best_bid and best_ask:
            spread = best_ask - best_bid
            mid = (best_ask + best_bid) / 2
            self.spread_label.configure(
                text=f"  Spread: ${spread:,.2f}  │  Mid: ${mid:,.2f}  │  Trades: {len(self.book.trades)}")
        else:
            self.spread_label.configure(text="  No spread available")

        # Draw bids
        for price, qty, count, oids in bids:
            row = ttk.Frame(self.bid_frame, style="Dark.TFrame")
            row.pack(fill=tk.X, pady=1)

            bar_pct = qty / max_qty
            ids_str = ", ".join(oids[:3])
            if len(oids) > 3:
                ids_str += f" +{len(oids)-3}"

            price_lbl = tk.Label(row, text=f"${price:>10,.2f}", font=("Consolas", 10),
                                 bg="#0d1117", fg="#3fb950", anchor="e", width=14)
            price_lbl.pack(side=tk.LEFT)

            qty_lbl = tk.Label(row, text=f"{qty:>8.2f}", font=("Consolas", 10),
                               bg="#0d1117", fg="#3fb950", anchor="e", width=10)
            qty_lbl.pack(side=tk.LEFT)

            cnt_lbl = tk.Label(row, text=f"{count:>4}", font=("Consolas", 10),
                               bg="#0d1117", fg="#3fb950", anchor="e", width=8)
            cnt_lbl.pack(side=tk.LEFT)

            bar_canvas = tk.Canvas(row, width=200, height=18, bg="#0d1117",
                                   highlightthickness=0)
            bar_canvas.pack(side=tk.LEFT, padx=(8, 0))
            bar_width = int(bar_pct * 190)
            bar_canvas.create_rectangle(0, 2, bar_width, 16, fill="#1a3d1a", outline="")
            bar_canvas.create_text(bar_width + 4, 9, text=ids_str, fill="#406e40",
                                   font=("Consolas", 7), anchor="w")

        # Stats
        total_bid_qty = sum(qty for _, qty, _, _ in bids)
        total_ask_qty = sum(qty for _, qty, _, _ in asks)
        total_vol = sum(t.quantity for t in self.book.trades)
        total_val = sum(t.price * t.quantity for t in self.book.trades)
        active = len(self.book.orders)

        stats = (
            f"Active orders:  {active}\n"
            f"Bid liquidity:  {total_bid_qty:,.2f} BTC\n"
            f"Ask liquidity:  {total_ask_qty:,.2f} BTC\n"
            f"Total trades:   {len(self.book.trades)}\n"
            f"Total volume:   {total_vol:,.2f} BTC\n"
            f"Total value:    ${total_val:,.0f}"
        )
        self.stats_label.configure(text=stats)


    def _log(self, msg, tag="info"):
        self.log_text.configure(state="normal")
        timestamp = time.strftime("%H:%M:%S")
        self.log_text.insert("1.0", f"[{timestamp}] {msg}\n", tag)
        # Keep max 100 lines
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > 100:
            self.log_text.delete("100.0", tk.END)
        self.log_text.configure(state="disabled")

    def _place_order(self, side):
        try:
            qty = float(self.qty_var.get())
        except ValueError:
            messagebox.showerror("Error", "Invalid quantity")
            return

        order_type = self.order_type_var.get()
        oid = self.book.next_id("MAN")
        tid = "MANUAL"

        if order_type == "market":
            if side == "bid":
                trades = self.book.market_buy(oid, qty)
                self._log(f"MARKET BUY {qty:.2f} BTC  [{oid}]", "buy")
            else:
                trades = self.book.market_sell(oid, qty)
                self._log(f"MARKET SELL {qty:.2f} BTC  [{oid}]", "sell")
            for t in trades:
                self._log(f"  FILL: {t.quantity:.2f} @ ${t.price:,.2f}  buyer={t.buy_order_id} seller={t.sell_order_id}", "trade")
        else:
            try:
                price = float(self.price_var.get())
            except ValueError:
                messagebox.showerror("Error", "Invalid price")
                return
            trades = self.book.add_limit_order(oid, tid, side, price, qty)
            action = "BUY" if side == "bid" else "SELL"
            self._log(f"LIMIT {action} {qty:.2f} BTC @ ${price:,.2f}  [{oid}]", "buy" if side == "bid" else "sell")
            for t in trades:
                self._log(f"  FILL: {t.quantity:.2f} @ ${t.price:,.2f}  buyer={t.buy_order_id} seller={t.sell_order_id}", "trade")

        self._refresh_display()

    def _cancel_order(self):
        oid = self.cancel_var.get().strip()
        if not oid:
            return
        result = self.book.cancel_order(oid)
        if result:
            self._log(f"CANCEL {oid}  ({result.side} {result.remaining:.2f} @ ${result.price:,.2f})", "cancel")
        else:
            self._log(f"CANCEL FAILED — {oid} not found", "cancel")
        self.cancel_var.set("")
        self._refresh_display()


    def _random_order(self, side):
        best_bid = self.book.get_best_bid() or 50000
        best_ask = self.book.get_best_ask() or 50200

        mid = (best_bid + best_ask) / 2
        spread = best_ask - best_bid

        is_market = random.random() < 0.25

        if is_market:
            qty = round(random.uniform(0.1, 3.0), 2)
            oid = self.book.next_id("RND")
            if side == "bid":
                trades = self.book.market_buy(oid, qty)
                self._log(f"MARKET BUY {qty:.2f} BTC  [{oid}]", "buy")
            else:
                trades = self.book.market_sell(oid, qty)
                self._log(f"MARKET SELL {qty:.2f} BTC  [{oid}]", "sell")
            for t in trades:
                self._log(f"  FILL: {t.quantity:.2f} @ ${t.price:,.2f}", "trade")
        else:
            qty = round(random.uniform(0.1, 5.0), 2)
            if side == "bid":
                price = round(mid - random.uniform(0, spread * 3), 2)
            else:
                price = round(mid + random.uniform(0, spread * 3), 2)

            oid = self.book.next_id("RND")
            trades = self.book.add_limit_order(oid, "BOT", side, price, qty)
            action = "BUY" if side == "bid" else "SELL"
            self._log(f"LIMIT {action} {qty:.2f} BTC @ ${price:,.2f}  [{oid}]",
                      "buy" if side == "bid" else "sell")
            for t in trades:
                self._log(f"  FILL: {t.quantity:.2f} @ ${t.price:,.2f}", "trade")

        self._refresh_display()


    def _toggle_auto(self):
        self.auto_running = not self.auto_running
        if self.auto_running:
            self.auto_btn.configure(text="■ STOP AUTO-TRADE")
            self._auto_step()
        else:
            self.auto_btn.configure(text="▶ START AUTO-TRADE")

    def _auto_step(self):
        if not self.auto_running:
            return

        # Random action
        action = random.choices(
            ["buy", "sell", "cancel"],
            weights=[45, 45, 10],
            k=1
        )[0]

        if action == "cancel" and self.book.orders:
            oid = random.choice(list(self.book.orders.keys()))
            result = self.book.cancel_order(oid)
            if result:
                self._log(f"CANCEL {oid}", "cancel")
        else:
            side = "bid" if action == "buy" else "ask"
            self._random_order(side)

        self._refresh_display()

        # Schedule next step (200-800ms interval for visible speed)
        delay = random.randint(200, 800)
        self.root.after(delay, self._auto_step)


    def _reset_book(self):
        self.auto_running = False
        self.auto_btn.configure(text="▶ START AUTO-TRADE")
        self.book = OrderBook()
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", tk.END)
        self.log_text.configure(state="disabled")
        self._seed_book()
        self._refresh_display()
        self._log("Book reset with fresh liquidity", "info")

    def _seed_book(self):
        # Market makers provide initial liquidity
        asks = [
            (50100, 1.2), (50100, 0.8),
            (50150, 2.5), (50150, 2.0),
            (50200, 1.8),
            (50250, 4.0),
            (50300, 3.0),
            (50350, 2.5),
        ]
        bids = [
            (49950, 3.0), (49950, 1.0),
            (49900, 2.0), (49900, 2.5),
            (49850, 1.5), (49850, 2.0),
            (49800, 5.0),
            (49700, 3.5),
        ]

        for price, qty in asks:
            oid = self.book.next_id("INI")
            self.book.add_order(oid, "MM", "ask", price, qty)

        for price, qty in bids:
            oid = self.book.next_id("INI")
            self.book.add_order(oid, "MM", "bid", price, qty)



if __name__ == "__main__":
    root = tk.Tk()
    app = OrderBookGUI(root)
    root.mainloop()