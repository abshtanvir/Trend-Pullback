"use client";

import React, { useEffect, useState, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import axios from 'axios';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow
} from '@/components/ui/table';
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Filter, PauseCircle, PlayCircle, Activity, Zap, ShieldAlert, BarChart3, CheckCircle2, XCircle, HelpCircle } from 'lucide-react';
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover';
import { toast } from 'sonner';
import { cn } from '@/lib/utils';
import { api } from '@/lib/api';

// --- Types ---
interface DecisionEvent {
    id?: number;
    ts_utc?: string; // DB field
    timestamp?: string; // SSE field
    cycle_id: string;
    symbol: string;
    timeframe: string;
    signal_direction: string;
    decision: "ENTER" | "REJECT" | "HOLD";
    reject_reason: string;
    adx_value: number | null;
    adx_threshold: number | null;
    ema50: number | null;
    close_price: number | null;
    rsi_value: number | null;
    diagnostics: {
        trend_long: boolean;
        trend_short: boolean;
        close_above_ema50: boolean;
        close_below_ema50: boolean;
        touched_ema_long: boolean;
        touched_ema_short: boolean;
        rsi_ok_long: boolean;
        rsi_ok_short: boolean;
        fail_reason: string;
    } | null;
    cooldown_active: boolean;
    cooldown_remaining_minutes: number;
    using_closed_candle: boolean;
}

interface CooldownInfo {
    symbol: string;
    cooldown_active: boolean;
    minutes_remaining: number;
    last_stop_loss_time: string | null;
}

export default function ActivityPage() {
    const [decisions, setDecisions] = useState<DecisionEvent[]>([]);
    const [isConnected, setIsConnected] = useState(false);
    const [filterSymbol, setFilterSymbol] = useState<string>("");

    // 1. Initial Load
    const { data: initialHistory, isLoading } = useQuery({
        queryKey: ['decisions-history'],
        queryFn: async () => {
            const res = await api.get<DecisionEvent[]>('/activity/decisions?limit=50');
            return res.data;
        }
    });

    useEffect(() => {
        if (initialHistory) {
            setDecisions(initialHistory);
        }
    }, [initialHistory]);

    // 2. SSE Connection
    useEffect(() => {
        const baseURL = api.defaults.baseURL || "http://localhost:8000";
        const eventSource = new EventSource(`${baseURL}/activity/decisions/stream`);

        eventSource.onopen = () => {
            setIsConnected(true);
            toast.success("Connected to Live Strategy Stream");
        };

        eventSource.onmessage = (event) => {
            try {
                const data = JSON.parse(event.data);
                if (data.type === 'connected') return;

                // Add new decision to top
                setDecisions(prev => [data, ...prev].slice(0, 100)); // Keep last 100

                // Toast on ENTER
                if (data.decision === 'ENTER') {
                    toast.success(`Signal DETECTED: ${data.signal_direction} ${data.symbol}`);
                }
            } catch (e) {
                console.error("SSE Parse Error", e);
            }
        };

        eventSource.onerror = (err) => {
            console.error("SSE Error", err);
            setIsConnected(false);
            eventSource.close();
        };

        return () => {
            eventSource.close();
        };
    }, []);

    // 3. Stats Calculation
    const stats = React.useMemo(() => {
        let blockedAdx = 0;
        let blockedMom = 0;
        let blockedCool = 0;
        let signals = 0;

        decisions.forEach(d => {
            if (d.decision === 'ENTER') signals++;
            if (d.reject_reason === 'ADX') blockedAdx++;
            if (d.reject_reason === 'MOMENTUM') blockedMom++;
            if (d.reject_reason === 'COOLDOWN') blockedCool++;
        });

        return { signals, blockedAdx, blockedMom, blockedCool };
    }, [decisions]);

    // 4. Cooldowns Query
    const { data: cooldowns } = useQuery({
        queryKey: ['cooldowns'],
        queryFn: async () => {
            const res = await api.get<CooldownInfo[]>('/cooldowns');
            return res.data;
        },
        refetchInterval: 5000 // Poll every 5s
    });

    // 5. Debug Actions
    const handleForceSL = async () => {
        const symbol = prompt("Enter Symbol to Force SL (e.g. BTCUSDT):", "BTCUSDT");
        if (!symbol) return;
        try {
            await api.post(`/debug/force_sl?symbol=${symbol}`);
            toast.success("Force SL sent. Check Cooldowns.");
        } catch (e) {
            toast.error("Failed to force SL");
        }
    };

    const handleEmitTest = async () => {
        try {
            await api.post('/debug/emit_test_decision');
            toast.success("Test event emitted");
        } catch (e) {
            toast.error("Failed to emit test event");
        }
    };

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <div>
                    <h1 className="text-3xl font-bold tracking-tight">Live Strategy Activity</h1>
                    <div className="flex items-center gap-2 mt-2">
                        <Badge variant={isConnected ? "default" : "destructive"}>
                            {isConnected ? "● Live Stream Connected" : "○ Disconnected"}
                        </Badge>
                        <span className="text-muted-foreground text-sm">
                            Showing last {decisions.length} decisions
                        </span>
                    </div>
                </div>
                <div className="flex gap-2">
                    <Button variant="outline" onClick={handleEmitTest} size="sm">
                        <Zap className="mr-2 h-4 w-4" />
                        Test Event
                    </Button>
                    <Button variant="destructive" onClick={handleForceSL} size="sm">
                        <ShieldAlert className="mr-2 h-4 w-4" />
                        Force SL (Debug)
                    </Button>
                </div>
            </div>

            {/* Stats Cards */}
            <div className="grid gap-4 md:grid-cols-4">
                <Card>
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium">Signals Generated</CardTitle>
                        <Activity className="h-4 w-4 text-green-500" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-2xl font-bold">{stats.signals}</div>
                        <p className="text-xs text-muted-foreground">in current feed</p>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium">Blocked by ADX</CardTitle>
                        <BarChart3 className="h-4 w-4 text-yellow-500" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-2xl font-bold">{stats.blockedAdx}</div>
                        <p className="text-xs text-muted-foreground">Low trend strength</p>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium">Blocked by Momentum</CardTitle>
                        <Zap className="h-4 w-4 text-orange-500" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-2xl font-bold">{stats.blockedMom}</div>
                        <p className="text-xs text-muted-foreground">Weak confirmation</p>
                    </CardContent>
                </Card>
                <Card>
                    <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
                        <CardTitle className="text-sm font-medium">Blocked by Cooldown</CardTitle>
                        <PauseCircle className="h-4 w-4 text-red-500" />
                    </CardHeader>
                    <CardContent>
                        <div className="text-2xl font-bold">{stats.blockedCool}</div>
                        <p className="text-xs text-muted-foreground">Risk management active</p>
                    </CardContent>
                </Card>
            </div>

            {/* Cooldown Activity Panel */}
            {cooldowns && cooldowns.some(c => c.cooldown_active) && (
                <Alert variant="destructive">
                    <ShieldAlert className="h-4 w-4" />
                    <AlertTitle>Active Cooldowns</AlertTitle>
                    <AlertDescription>
                        Traffic Control engaged for: {cooldowns.filter(c => c.cooldown_active).map(c =>
                            `${c.symbol} (${c.minutes_remaining.toFixed(1)}m left)`
                        ).join(', ')}
                    </AlertDescription>
                </Alert>
            )}

            {/* Decisions Table */}
            <Card>
                <CardHeader>
                    <div className="flex items-center justify-between">
                        <CardTitle>Decision Feed</CardTitle>
                        {/* Filter Input */}
                        <div className="flex items-center gap-2">
                            <Filter className="h-4 w-4 text-muted-foreground" />
                            <input
                                className="h-8 w-[150px] rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm transition-colors focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                                placeholder="Filter Symbol..."
                                value={filterSymbol}
                                onChange={(e) => setFilterSymbol(e.target.value)}
                            />
                        </div>
                    </div>
                </CardHeader>
                <CardContent>
                    <div className="rounded-md border">
                        <Table>
                            <TableHeader>
                                <TableRow>
                                    <TableHead>Time</TableHead>
                                    <TableHead>Symbol</TableHead>
                                    <TableHead>Direction</TableHead>
                                    <TableHead>Decision</TableHead>
                                    <TableHead>Reason</TableHead>
                                    <TableHead>ADX</TableHead>
                                    <TableHead>Analysis</TableHead>
                                    <TableHead>Candle State</TableHead>
                                </TableRow>
                            </TableHeader>
                            <TableBody>
                                {decisions
                                    .filter(d => (d.symbol || "").includes(filterSymbol.toUpperCase()))
                                    .map((decision) => (
                                        <TableRow key={decision.cycle_id} className={decision.decision === 'ENTER' ? "bg-green-500/10" : ""}>
                                            <TableCell className="font-mono text-xs">
                                                {decision.timestamp ?
                                                    new Date(decision.timestamp).toLocaleTimeString() :
                                                    (decision.ts_utc ? new Date(decision.ts_utc).toLocaleTimeString() : "-")
                                                }
                                            </TableCell>
                                            <TableCell className="font-bold">{decision.symbol}</TableCell>
                                            <TableCell>
                                                <Badge variant={decision.signal_direction === 'LONG' ? "default" : (decision.signal_direction === 'SHORT' ? "destructive" : "outline")}>
                                                    {decision.signal_direction}
                                                </Badge>
                                            </TableCell>
                                            <TableCell>
                                                <span className={cn(
                                                    "font-bold",
                                                    decision.decision === 'ENTER' ? "text-green-500" :
                                                        decision.decision === 'REJECT' ? "text-red-500" : "text-muted-foreground"
                                                )}>
                                                    {decision.decision}
                                                </span>
                                            </TableCell>
                                            <TableCell>{decision.reject_reason}</TableCell>
                                            <TableCell>
                                                <div className="flex items-center gap-2">
                                                    <span className={cn(
                                                        "font-mono",
                                                        (decision.adx_value || 0) < (decision.adx_threshold || 25) ? "text-red-500" : "text-green-500"
                                                    )}>
                                                        {decision.adx_value?.toFixed(1) ?? "-"}
                                                    </span>
                                                    <span className="text-xs text-muted-foreground">
                                                        / {decision.adx_threshold ?? 25}
                                                    </span>
                                                </div>
                                            </TableCell>
                                            <TableCell>
                                                <Popover>
                                                    <PopoverTrigger asChild>
                                                        <Button variant="ghost" size="sm" className="h-8 w-8 p-0">
                                                            <HelpCircle className="h-4 w-4 text-muted-foreground" />
                                                        </Button>
                                                    </PopoverTrigger>
                                                    <PopoverContent className="w-80">
                                                        <div className="space-y-4">
                                                            <div className="space-y-2">
                                                                <h4 className="font-medium leading-none">Analysis Logic</h4>
                                                                <p className="text-sm text-muted-foreground">
                                                                    Why was this decision made?
                                                                </p>
                                                            </div>
                                                            {decision.diagnostics ? (
                                                                <div className="grid gap-2">
                                                                    <div className="text-sm font-semibold">LONG Criteria</div>
                                                                    <div className="grid grid-cols-2 gap-1 text-sm bg-muted/20 p-2 rounded">
                                                                        <div className="flex items-center gap-2">
                                                                            {console.log("Diagnostics:", decision.diagnostics)}
                                                                            {decision.diagnostics.trend_long ? <CheckCircle2 className="h-4 w-4 text-green-500" /> : <XCircle className="h-4 w-4 text-red-500" />}
                                                                            <span>Trend ({String(decision.diagnostics.trend_long)})</span>
                                                                        </div>
                                                                        <div className="flex items-center gap-2">
                                                                            {decision.diagnostics.close_above_ema50 ? <CheckCircle2 className="h-4 w-4 text-green-500" /> : <XCircle className="h-4 w-4 text-red-500" />}
                                                                            <span>Close &gt; EMA ({String(decision.diagnostics.close_above_ema50)})</span>
                                                                        </div>
                                                                        <div className="flex items-center gap-2">
                                                                            {decision.diagnostics.touched_ema_long ? <CheckCircle2 className="h-4 w-4 text-green-500" /> : <XCircle className="h-4 w-4 text-red-500" />}
                                                                            <span>Touched EMA</span>
                                                                        </div>
                                                                        <div className="flex items-center gap-2">
                                                                            {decision.diagnostics.rsi_ok_long ? <CheckCircle2 className="h-4 w-4 text-green-500" /> : <XCircle className="h-4 w-4 text-red-500" />}
                                                                            <span>RSI ({decision.rsi_value?.toFixed(0)})</span>
                                                                        </div>
                                                                    </div>

                                                                    <div className="text-sm font-semibold mt-2">SHORT Criteria</div>
                                                                    <div className="grid grid-cols-2 gap-1 text-sm bg-muted/20 p-2 rounded">
                                                                        <div className="flex items-center gap-2">
                                                                            {decision.diagnostics.trend_short ? <CheckCircle2 className="h-4 w-4 text-green-500" /> : <XCircle className="h-4 w-4 text-red-500" />}
                                                                            <span>Trend</span>
                                                                        </div>
                                                                        <div className="flex items-center gap-2">
                                                                            {decision.diagnostics.close_below_ema50 ? <CheckCircle2 className="h-4 w-4 text-green-500" /> : <XCircle className="h-4 w-4 text-red-500" />}
                                                                            <span>Close &lt; EMA</span>
                                                                        </div>
                                                                        <div className="flex items-center gap-2">
                                                                            {decision.diagnostics.touched_ema_short ? <CheckCircle2 className="h-4 w-4 text-green-500" /> : <XCircle className="h-4 w-4 text-red-500" />}
                                                                            <span>Touched EMA</span>
                                                                        </div>
                                                                        <div className="flex items-center gap-2">
                                                                            {decision.diagnostics.rsi_ok_short ? <CheckCircle2 className="h-4 w-4 text-green-500" /> : <XCircle className="h-4 w-4 text-red-500" />}
                                                                            <span>RSI ({decision.rsi_value?.toFixed(0)})</span>
                                                                        </div>
                                                                    </div>

                                                                    {decision.diagnostics.fail_reason && (
                                                                        <div className="mt-2 text-xs font-mono bg-muted p-2 rounded">
                                                                            {decision.diagnostics.fail_reason}
                                                                        </div>
                                                                    )}
                                                                </div>
                                                            ) : (
                                                                <div className="text-sm text-muted-foreground italic">No detailed diagnostics available</div>
                                                            )}
                                                        </div>
                                                    </PopoverContent>
                                                </Popover>
                                            </TableCell>
                                            <TableCell>
                                                {decision.using_closed_candle ? (
                                                    <Badge variant="secondary" className="text-xs">Closed</Badge>
                                                ) : (
                                                    <Badge variant="outline" className="text-xs border-yellow-500 text-yellow-500">Partial</Badge>
                                                )}
                                            </TableCell>
                                        </TableRow>
                                    ))}
                                {decisions.length === 0 && (
                                    <TableRow>
                                        <TableCell colSpan={8} className="h-24 text-center">
                                            No recent activity. Waiting for stream...
                                        </TableCell>
                                    </TableRow>
                                )}
                            </TableBody>
                        </Table>
                    </div>
                </CardContent>
            </Card>
        </div>
    );
}
