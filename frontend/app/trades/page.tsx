"use client";

import { useTrades } from "@/lib/hooks";
import { Trade } from "@/lib/api";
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
import { format } from "date-fns";

export default function TradesPage() {
    const { data: trades, isLoading } = useTrades();

    if (isLoading) {
        return <div className="flex justify-center p-10"><Loader2 className="animate-spin" /></div>;
    }

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <h2 className="text-3xl font-bold tracking-tight">Trade History</h2>
            </div>

            <Card>
                <CardHeader>
                    <CardTitle>Closed Trades</CardTitle>
                </CardHeader>
                <CardContent>
                    <Table>
                        <TableHeader>
                            <TableRow>
                                <TableHead>Opened</TableHead>
                                <TableHead>Closed</TableHead>
                                <TableHead>Symbol</TableHead>
                                <TableHead>Side</TableHead>
                                <TableHead>Size (Lev)</TableHead>
                                <TableHead>Margin</TableHead>
                                <TableHead>Entry Price</TableHead>
                                <TableHead>Exit Price</TableHead>
                                <TableHead>Gross PnL</TableHead>
                                <TableHead>Net PnL</TableHead>
                                <TableHead>ROI %</TableHead>
                                <TableHead>Fees</TableHead>
                                <TableHead>Duration</TableHead>
                                <TableHead>Reason</TableHead>
                                <TableHead>Status</TableHead>
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            {trades?.map((trade: Trade) => {
                                const pnlGross = trade.realized_pnl_gross || trade.realized_pnl || 0; // Fallback
                                const pnlNet = trade.realized_pnl_net || (pnlGross - (trade.total_fees || 0));
                                const roi = trade.roi_percent || 0;
                                const isPositive = pnlNet >= 0;
                                const isOpen = trade.status === "OPEN";

                                return (
                                    <TableRow key={trade.id}>
                                        <TableCell className="font-mono text-xs">
                                            {format(new Date(trade.opened_at), "MM-dd HH:mm")}
                                        </TableCell>
                                        <TableCell className="font-mono text-xs">
                                            {trade.closed_at ? format(new Date(trade.closed_at), "MM-dd HH:mm") : "-"}
                                        </TableCell>
                                        <TableCell className="font-medium">{trade.symbol}</TableCell>
                                        <TableCell className={trade.side === "LONG" ? "text-green-600 font-bold" : "text-red-600 font-bold"}>
                                            {trade.side}
                                        </TableCell>
                                        <TableCell>
                                            <div className="flex flex-col">
                                                <span>{trade.qty}</span>
                                                <span className="text-xs text-muted-foreground">{trade.leverage}x</span>
                                            </div>
                                        </TableCell>
                                        <TableCell>{formatCurrency(trade.margin_used || 0)}</TableCell>
                                        <TableCell>{formatCurrency(trade.entry_price || 0)}</TableCell>
                                        <TableCell>{trade.exit_price ? formatCurrency(trade.exit_price) : "-"}</TableCell>

                                        <TableCell className={isOpen ? "text-muted-foreground" : (pnlGross >= 0 ? "text-green-600" : "text-red-600")}>
                                            {trade.exit_price ? formatCurrency(pnlGross) : "-"}
                                        </TableCell>

                                        <TableCell className={isOpen ? "text-muted-foreground" : (isPositive ? "text-green-600 font-bold" : "text-red-600 font-bold")}>
                                            {trade.exit_price ? formatCurrency(pnlNet) : "-"}
                                        </TableCell>

                                        <TableCell className={isOpen ? "text-muted-foreground" : (roi >= 0 ? "text-green-600 font-bold" : "text-red-600 font-bold")}>
                                            {trade.exit_price ? `${roi.toFixed(2)}%` : "-"}
                                        </TableCell>

                                        <TableCell className="text-red-500 text-xs">-{formatCurrency(trade.total_fees || 0)}</TableCell>
                                        <TableCell>
                                            {trade.duration_seconds ? (
                                                <span className="text-xs font-mono">
                                                    {trade.duration_seconds < 60
                                                        ? `${Math.floor(trade.duration_seconds)}s`
                                                        : trade.duration_seconds < 3600
                                                            ? `${Math.floor(trade.duration_seconds / 60)}m`
                                                            : `${(trade.duration_seconds / 3600).toFixed(1)}h`}
                                                </span>
                                            ) : "-"}
                                        </TableCell>
                                        <TableCell>
                                            <span className="text-xs text-muted-foreground">{trade.exit_reason || "-"}</span>
                                        </TableCell>
                                        <TableCell>
                                            <span className={`text-[10px] uppercase border px-1 rounded ${isOpen ? "bg-green-100 text-green-800" : "bg-muted"}`}>
                                                {trade.status}
                                            </span>
                                        </TableCell>
                                    </TableRow>
                                );
                            })}
                            {trades?.length === 0 && (
                                <TableRow>
                                    <TableCell colSpan={12} className="text-center h-24 text-muted-foreground">
                                        No trades found.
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
