"use client";

import { useConfig, useHealth, usePositions, useTrades } from "@/lib/hooks";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Activity, CreditCard, DollarSign, TrendingUp, Power, Play, Square, RefreshCw } from "lucide-react";
import { formatCurrency } from "@/lib/utils";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { useEffect, useState, useRef } from "react";
import { getBotStatus, startBot, stopBot, getLogs } from "@/lib/api";
import { toast } from "sonner";

export default function DashboardPage() {
    const { data: config } = useConfig();
    const { data: health } = useHealth();
    const { data: positions } = usePositions();
    const { data: trades } = useTrades();

    // Bot Status State
    const [botActive, setBotActive] = useState<boolean>(false);
    const [loading, setLoading] = useState(false);
    const [logs, setLogs] = useState<string[]>([]);

    // Poll Bot Status
    useEffect(() => {
        const fetchStatus = async () => {
            try {
                const status = await getBotStatus();
                setBotActive(status.active);
            } catch (e) {
                console.error("Failed to fetch bot status");
            }
        };
        fetchStatus();
        const interval = setInterval(fetchStatus, 5000);
        return () => clearInterval(interval);
    }, []);

    // Poll Logs
    useEffect(() => {
        const fetchLogs = async () => {
            try {
                const data = await getLogs();
                setLogs(data.logs);
            } catch (e) {
                console.error("Failed to fetch logs");
            }
        };
        fetchLogs(); // Initial
        const interval = setInterval(fetchLogs, 3000); // Poll every 3s
        return () => clearInterval(interval);
    }, []);

    // Scroll to bottom of logs
    const logContainerRef = useRef<HTMLDivElement>(null);
    useEffect(() => {
        if (logContainerRef.current) {
            logContainerRef.current.scrollTop = logContainerRef.current.scrollHeight;
        }
    }, [logs]);

    const handleToggleBot = async () => {
        setLoading(true);
        try {
            if (botActive) {
                await stopBot();
                setBotActive(false);
                toast.success("Bot Stopped");
            } else {
                await startBot();
                setBotActive(true);
                toast.success("Bot Started");
            }
        } catch (e) {
            toast.error("Failed to toggle bot");
        } finally {
            setLoading(false);
        }
    };

    // Calcs
    const activePositionsCount = positions ? positions.length : 0;
    const closedTrades = trades ? trades.filter((t: any) => t.realized_pnl !== null && t.realized_pnl !== undefined) : [];

    const totalPnL = closedTrades.reduce((sum: number, t: any) => sum + (t.realized_pnl || 0), 0);
    const winningTrades = closedTrades.filter((t: any) => (t.realized_pnl || 0) > 0).length;
    const winRate = closedTrades.length > 0 ? (winningTrades / closedTrades.length) * 100 : 0;

    return (
        <div className="space-y-6">
            {/* Warning Banner */}
            <div className="bg-yellow-100 dark:bg-yellow-900/20 border-l-4 border-yellow-500 text-yellow-700 dark:text-yellow-200 p-4" role="alert">
                <p className="font-bold">Risk Warning</p>
                <p>Trading futures involves significant risk. Paper trading results does not guarantee live performance.</p>
            </div>

            {/* Top Stats Row */}
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
                <Card>
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium">Status</CardTitle>
                        <Activity className={`h-4 w-4 ${health?.status === "ok" ? "text-green-500" : "text-red-500"}`} />
                    </CardHeader>
                    <CardContent>
                        <div className="flex items-center justify-between">
                            <div>
                                <div className="text-2xl font-bold">{health?.status === "ok" ? "Operational" : "Offline"}</div>
                                <p className="text-xs text-muted-foreground">Mode: {config?.MODE}</p>
                            </div>
                            <div className={`px-2 py-1 rounded text-xs font-bold ${botActive ? "bg-green-100 text-green-800" : "bg-red-100 text-red-800"}`}>
                                {botActive ? "RUNNING" : "STOPPED"}
                            </div>
                        </div>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium">Active Positions</CardTitle>
                        <TrendingUp className="h-4 w-4 text-muted-foreground" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-2xl font-bold">{activePositionsCount}</div>
                        <p className="text-xs text-muted-foreground">Max allowed: {config?.MAX_OPEN_POSITIONS}</p>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium">Total Realized PnL</CardTitle>
                        <DollarSign className="h-4 w-4 text-muted-foreground" />
                    </CardHeader>
                    <CardContent>
                        <div className={`text-2xl font-bold ${totalPnL >= 0 ? "text-green-600" : "text-red-600"}`}>
                            {formatCurrency(totalPnL)}
                        </div>
                        <p className="text-xs text-muted-foreground">{closedTrades.length} closed trades</p>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium">Win Rate</CardTitle>
                        <Activity className="h-4 w-4 text-muted-foreground" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-2xl font-bold">{winRate.toFixed(1)}%</div>
                        <p className="text-xs text-muted-foreground">in current session</p>
                    </CardContent>
                </Card>
            </div>

            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-7">
                {/* Live Activity Logs */}
                <Card className="col-span-4 max-h-[500px] flex flex-col">
                    <CardHeader className="flex flex-row items-center justify-between">
                        <CardTitle>Live Activity</CardTitle>
                        <RefreshCw className="h-4 w-4 text-muted-foreground animate-spin-slow" />
                    </CardHeader>
                    <CardContent className="flex-1 overflow-hidden p-0">
                        <div
                            ref={logContainerRef}
                            className="h-[400px] overflow-y-auto p-4 font-mono text-xs space-y-1 bg-black/90 text-green-400"
                        >
                            {logs.length === 0 ? (
                                <div className="text-gray-500 italic">No logs available...</div>
                            ) : (
                                logs.map((log, i) => (
                                    <div key={i} className="break-all border-b border-gray-800 pb-0.5 mb-0.5">
                                        {log}
                                    </div>
                                ))
                            )}
                        </div>
                    </CardContent>
                </Card>

                {/* Quick Actions / Control Panel */}
                <Card className="col-span-3">
                    <CardHeader>
                        <CardTitle>Bot Control</CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-4">
                        <div className="grid grid-cols-2 gap-4">
                            <Button
                                variant={botActive ? "destructive" : "default"}
                                className="w-full h-20 text-lg flex flex-col gap-2"
                                onClick={handleToggleBot}
                                disabled={loading}
                            >
                                {botActive ? (
                                    <>
                                        <Square className="h-6 w-6 fill-current" />
                                        STOP BOT
                                    </>
                                ) : (
                                    <>
                                        <Play className="h-6 w-6 fill-current" />
                                        START BOT
                                    </>
                                )}
                            </Button>

                            <div className="space-y-2">
                                <Button className="w-full" variant="outline" asChild>
                                    <Link href="/config">Configuration</Link>
                                </Button>
                                <Button className="w-full" variant="secondary" asChild>
                                    <Link href="/trades">Full History</Link>
                                </Button>
                            </div>
                        </div>

                        <div className="mt-4 p-4 bg-muted rounded-lg">
                            <h4 className="text-sm font-semibold mb-2">Current Strategy</h4>
                            <div className="text-xs text-muted-foreground">
                                <p>Strategy: Trend Pullback (Vol)</p>
                                <p>Timeframe: 1h / 15m</p>
                                <p>Target: {config?.TRADING_SYMBOLS.join(", ")}</p>
                            </div>
                        </div>
                    </CardContent>
                </Card>
            </div>
        </div>
    );
}
