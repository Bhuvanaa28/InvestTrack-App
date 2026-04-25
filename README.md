# InvestTrack App

InvestTrack is a stock portfolio tracker and AI-powered investment assistant. It allows users to manage a global watchlist, set intelligent price and volatility alerts, and get AI-driven insights on their holdings.

## 🚀 Features

- **Global Watchlist**: Track stocks across US, Indian, UK, and other global exchanges with real-time price updates.
- **AI Assistant**: A Gemini-powered chat interface to analyze your watchlist, set alerts, and answer financial queries.
- **Smart Alerts**: Set target price levels, volatility surges, or percentage change triggers.
- **Technical Indicators**: Automatic calculation of MA20 and MA50 for every tracked stock.

## 🛠️ Components

- **Backend**: Python Flask server handling API routes, data persistence, and background tasks.
- **Frontend**: A sleek, responsive dashboard built with Vanilla CSS and Modern JavaScript.
- **AI Engine**: Integrated with Google Gemini for sophisticated natural language processing and tool use.
- **Data Store**: Persistent JSON storage with file locking and schema migration support.

## ⚙️ Setup

1. **Install Dependencies**:
   ```bash
   pip install - requirements.txt
   ```
2. **Configure Environment**:
   Create a `.env` file to store the API_KEY:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```
3. **Run the App**:
   ```bash
   python src/app.py
   ```
   Open `http://localhost:5000` in your browser.

---


## Watch the demo here

[![IMAGE ALT TEXT HERE](https://img.youtube.com/vi/JFrAbM_jvWQ/0.jpg)](https://youtu.be/JFrAbM_jvWQ)

---