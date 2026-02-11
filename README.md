# Order Book Visualizer

A real-time order book implementation with interactive GUI visualization built in Python.

## Features

- **Complete Order Book Engine**
  - Limit orders with price-time priority
  - Market orders with immediate execution
  - Order cancellation and modification
  - Efficient matching using heaps and deques

- **Interactive GUI**
  - Real-time order book visualization
  - Manual order placement (limit/market)
  - Auto-trading simulation
  - Trade log with color-coded entries
  - Live statistics and metrics

## Installation

1. Clone the repository:
```bash
git clone <your-repo-url>
cd order_book
```

2. Create and activate virtual environment:
```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Run the application:
```bash
python order_book.py
```

## Usage

### Manual Trading
- Select order type (limit/market)
- Enter price and quantity
- Click BUY or SELL buttons

### Auto-Trading
- Click "START AUTO-TRADE" to simulate market activity
- Random orders will be placed automatically
- Click "STOP AUTO-TRADE" to pause

### Order Management
- Enter order ID in the cancel field to remove orders
- View real-time book depth and spread
- Monitor trade execution in the log

## Implementation Details

- Uses max-heap for bids and min-heap for asks
- Lazy deletion for cancelled orders
- FIFO queue at each price level
- Returns list of executed trades for each operation

## License

MIT
