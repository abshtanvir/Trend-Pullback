"use client";

import { useFills } from "@/lib/hooks";
import { Fill } from "@/lib/api";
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

export default function FillsPage() {
    const { data: fills, isLoading } = useFills();

    if (isLoading) {
        return <div className="flex justify-center p-10"><Loader2 className="animate-spin" /></div>;
    }

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <h2 className="text-3xl font-bold tracking-tight">Fills</h2>
            </div>

            <Card>
                <CardHeader>
                    <CardTitle>Recent Execution Events</CardTitle>
                </CardHeader>
                <CardContent>
                    <Table>
                        <TableHeader>
                            <TableRow>
                                <TableHead>Time</TableHead>
                                <TableHead>Symbol</TableHead>
                                <TableHead>Side</TableHead>
                                <TableHead>Kind</TableHead>
                                <TableHead>Qty</TableHead>
                                <TableHead>Price</TableHead>
                                <TableHead>Notional</TableHead>
                                <TableHead>Fee</TableHead>
                                <TableHead>Reason</TableHead>
                                <TableHead>Mode</TableHead>
                            </TableRow>
                        </TableHeader>
                        <TableBody>
                            {fills?.map((fill: Fill) => {
                                const notional = (fill.qty || 0) * fill.price;

                                return (
                                    <TableRow key={fill.id}>
                                        <TableCell className="font-mono text-xs">
                                            {fill.timestamp ? format(new Date(fill.timestamp), "yyyy-MM-dd HH:mm:ss") : "-"}
                                        </TableCell>
                                        <TableCell className="font-medium">{fill.symbol}</TableCell>
                                        <TableCell className={fill.side === "LONG" ? "text-green-600 font-bold" : "text-red-600 font-bold"}>
                                            {fill.side}
                                        </TableCell>
                                        <TableCell>
                                            <span className={`text-[10px] uppercase border px-1 rounded ${fill.kind === "OPEN" ? "bg-blue-100 text-blue-800" : "bg-orange-100 text-orange-800"}`}>
                                                {fill.kind}
                                            </span>
                                        </TableCell>
                                        <TableCell>{fill.qty}</TableCell>
                                        <TableCell>{formatCurrency(fill.price)}</TableCell>
                                        <TableCell>{formatCurrency(notional)}</TableCell>
                                        <TableCell className="text-red-500 text-xs">-{formatCurrency(fill.fee || 0)}</TableCell>
                                        <TableCell className="text-xs text-muted-foreground">{fill.reason || "-"}</TableCell>
                                        <TableCell>
                                            <span className="text-[10px] uppercase border px-1 rounded bg-muted">
                                                {fill.mode || "PAPER"}
                                            </span>
                                        </TableCell>
                                    </TableRow>
                                );
                            })}
                            {fills?.length === 0 && (
                                <TableRow>
                                    <TableCell colSpan={10} className="text-center h-24 text-muted-foreground">
                                        No fills found.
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
