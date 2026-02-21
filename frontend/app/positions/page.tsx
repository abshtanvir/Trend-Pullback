"use client";

import { usePositions } from "@/lib/hooks";
import { Position } from "@/lib/api";
import {
    Table,
    TableBody,
    TableCell,
    TableHead,
    TableHeader,
    TableRow,
} from "@/components/ui/table";
import {
    Card,
    CardContent,
    CardHeader,
    CardTitle,
} from "@/components/ui/card";
import { formatCurrency } from "@/lib/utils";
import { Loader2 } from "lucide-react";

export default function PositionsPage() {
    const { data: positions, isLoading } = usePositions();

    if (isLoading) {
        return <div className="flex justify-center p-10"><Loader2 className="animate-spin" /></div>;
    }

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <h2 className="text-3xl font-bold tracking-tight">Active Positions</h2>
            </div>

            <Card>
                <CardHeader>
                    <CardTitle>Open Positions</CardTitle>
                </CardHeader>
                <CardContent>
                    <Table>
                        <TableHeader>
                            <TableRow>
                                <TableHead>Symbol</TableHead>
                                <TableHead>Side</TableHead>
                                <TableHead>Size (Lev)</TableHead>
                                <TableHead>Margin</TableHead>
                                <TableHead>Entry Price</TableHead>
                                <TableHead>Mark Price</TableHead>
                                <TableHead>Unrealized PnL (ROI%)</TableHead>
                                <TableHead>Duration</TableHead>
                                <TableHead>Stop Loss</TableHead>
                                <TableHead>Take Profit</TableHead>
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            {positions?.map((pos: Position) => (
                                <TableRow key={pos.id}>
                                    <TableCell className="font-bold">{pos.symbol}</TableCell>
                                    <TableCell className={pos.side === "LONG" ? "text-green-600 font-medium" : "text-red-600 font-medium"}>
                                        {pos.side}
                                    </TableCell>
                                    <TableCell>
                                        <div className="flex flex-col">
                                            <span>{pos.current_qty}</span>
                                            <span className="text-xs text-muted-foreground">{pos.leverage}x</span>
                                        </div>
                                    </TableCell>
                                    <TableCell>{formatCurrency(pos.margin_used || 0)}</TableCell>
                                    <TableCell>{formatCurrency(pos.entry_price)}</TableCell>
                                    <TableCell>{formatCurrency(pos.mark_price)}</TableCell>
                                    <TableCell className={pos.unrealized_pnl >= 0 ? "text-green-600 font-bold" : "text-red-600 font-bold"}>
                                        {formatCurrency(pos.unrealized_pnl)}
                                        <div className="text-xs font-normal">
                                            {pos.unrealized_pnl_pct.toFixed(2)}%
                                        </div>
                                    </TableCell>
                                    <TableCell>
                                        {pos.duration_seconds < 60
                                            ? `${Math.floor(pos.duration_seconds)}s`
                                            : pos.duration_seconds < 3600
                                                ? `${Math.floor(pos.duration_seconds / 60)}m`
                                                : `${(pos.duration_seconds / 3600).toFixed(1)}h`}
                                    </TableCell>
                                    <TableCell>
                                        {pos.stop_loss_price ? (
                                            <div>
                                                {formatCurrency(pos.stop_loss_price)}
                                                {pos.sl_dist_pct && (
                                                    <div className="text-xs text-muted-foreground">
                                                        {pos.sl_dist_pct.toFixed(2)}% ({formatCurrency(pos.sl_risk_usdt || 0)})
                                                    </div>
                                                )}
                                            </div>
                                        ) : "-"}
                                    </TableCell>
                                    <TableCell>
                                        {pos.take_profit_price ? (
                                            <div>
                                                {formatCurrency(pos.take_profit_price)}
                                                {pos.tp_dist_pct && (
                                                    <div className="text-xs text-muted-foreground">
                                                        {pos.tp_dist_pct.toFixed(2)}% ({formatCurrency(pos.tp_reward_usdt || 0)})
                                                    </div>
                                                )}
                                            </div>
                                        ) : "-"}
                                    </TableCell>
                                </TableRow>
                            ))}
                            {positions?.length === 0 && (
                                <TableRow>
                                    <TableCell colSpan={8} className="text-center h-24 text-muted-foreground">
                                        No open positions.
                                    </TableCell>
                                </TableRow>
                            )}
                        </TableBody>
                    </Table>
                </CardContent>
            </Card>
        </div>
    );
}
