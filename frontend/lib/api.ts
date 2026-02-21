import axios from "axios";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export const api = axios.create({
    baseURL: API_BASE_URL,
    headers: {
        "Content-Type": "application/json",
    },
});

export interface Config {
    MODE: "PAPER" | "LIVE";
    TRADING_SYMBOLS: string[];
    MAX_OPEN_POSITIONS: number;
    MAX_DAILY_LOSS_PCT: number;
    RISK_PER_TRADE_PCT: number;
    LEVERAGE_CAP: number;
    [key: string]: any;
}

export interface Position {
    id: number;
    symbol: string;
    side: "LONG" | "SHORT";
    status: "OPEN" | "CLOSED";
    entry_price: number;
    current_qty: number;
    initial_qty: number;
    leverage: number;
    stop_loss_price?: number;
    take_profit_price?: number;
    opened_at: string;
    updated_at: string;
    closed_at?: string;
    pnl: number;
    margin_used: number;

    // Computed Fields
    mark_price: number;
    unrealized_pnl: number;
    unrealized_pnl_pct: number;
    duration_seconds: number;

    // Risk Metrics
    sl_dist_price?: number;
    sl_dist_pct?: number;
    sl_risk_usdt?: number;

    tp_dist_price?: number;
    tp_dist_pct?: number;
    tp_reward_usdt?: number;
}

export interface Trade {
    id: number;
    symbol: string;
    side: "LONG" | "SHORT";
    qty: number;

    entry_price: number;
    exit_price?: number;
    realized_pnl?: number;
    realized_pnl_gross?: number;
    realized_pnl_net?: number;
    roi_percent?: number;
    total_fees: number;

    leverage: number;
    margin_used: number;

    status: "OPEN" | "CLOSED";
    exit_reason?: string;

    opened_at: string;
    closed_at?: string;

    mode: "PAPER" | "LIVE";
    strategy?: string;
    position_id?: number;

    duration_seconds?: number;
}

export interface Fill {
    id: number;
    symbol: string;
    side: "LONG" | "SHORT";
    qty: number;
    price: number;
    fee: number;
    kind: "OPEN" | "CLOSE";
    reason?: string;
    timestamp: string;
    order_id?: string;
    mode: "PAPER" | "LIVE";
}

// Add generic response handlers if needed
api.interceptors.response.use(
    (response) => response,
    (error) => {
        // Handle global errors like 401 or network issues
        console.error("API Error:", error);
        return Promise.reject(error);
    }
);

// Bot Control
export const getBotStatus = async (): Promise<{ active: boolean }> => {
    const { data } = await api.get('/bot/status');
    return data;
};

export const startBot = async (): Promise<{ status: string; active: boolean }> => {
    const { data } = await api.post('/bot/start');
    return data;
};

export const stopBot = async (): Promise<{ status: string; active: boolean }> => {
    const { data } = await api.post('/bot/stop');
    return data;
};

export const getLogs = async (): Promise<{ logs: string[] }> => {
    const { data } = await api.get('/logs');
    return data;
};

export const getFills = async (): Promise<Fill[]> => {
    const { data } = await api.get('/fills');
    return data;
};

