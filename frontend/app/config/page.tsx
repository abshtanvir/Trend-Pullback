"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import * as z from "zod";
import { useConfig, useUpdateConfig } from "@/lib/hooks";
import { Button } from "@/components/ui/button";
import {
    Form,
    FormControl,
    FormDescription,
    FormField,
    FormItem,
    FormLabel,
    FormMessage,
} from "@/components/ui/form";
import { Input } from "@/components/ui/input";
import { Loader2 } from "lucide-react";
import { useEffect } from "react";
import { useToast } from "@/hooks/use-toast";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";


const formSchema = z.object({
    MODE: z.enum(["PAPER", "LIVE"]),
    MAX_OPEN_POSITIONS: z.coerce.number().min(1).max(10),
    MAX_DAILY_LOSS_PCT: z.coerce.number().min(0.1).max(10),
    RISK_PER_TRADE_PCT: z.coerce.number().min(0.1).max(5),
    LEVERAGE_CAP: z.coerce.number().min(1).max(20),
});

export default function ConfigPage() {
    const { data: config, isLoading } = useConfig();
    const { mutateAsync: updateConfig, isPending } = useUpdateConfig();
    const { toast } = useToast();

    const form = useForm<z.infer<typeof formSchema>>({
        resolver: zodResolver(formSchema),
        defaultValues: {
            MODE: "PAPER",
            MAX_OPEN_POSITIONS: 2,
            MAX_DAILY_LOSS_PCT: 2.0,
            RISK_PER_TRADE_PCT: 0.5,
            LEVERAGE_CAP: 3,
        },
    });

    useEffect(() => {
        if (config) {
            form.reset({
                MODE: config.MODE || "PAPER",
                MAX_OPEN_POSITIONS: config.MAX_OPEN_POSITIONS,
                MAX_DAILY_LOSS_PCT: config.MAX_DAILY_LOSS_PCT,
                RISK_PER_TRADE_PCT: config.RISK_PER_TRADE_PCT,
                LEVERAGE_CAP: config.LEVERAGE_CAP,
            });
        }
    }, [config, form]);

    async function onSubmit(values: z.infer<typeof formSchema>) {
        if (values.MODE === "LIVE" && config?.MODE !== "LIVE") {
            const confirm = window.prompt("Type 'LIVE' to confirm switching to real money trading.");
            if (confirm !== "LIVE") return;
        }

        const payload = {
            mode: values.MODE,
            max_open_positions: values.MAX_OPEN_POSITIONS,
            max_daily_loss_pct: values.MAX_DAILY_LOSS_PCT,
            risk_per_trade_pct: values.RISK_PER_TRADE_PCT,
            leverage_cap: values.LEVERAGE_CAP,
        };

        try {
            // @ts-ignore
            await updateConfig(payload);
            toast({
                title: "Configuration Saved",
                description: "Bot settings have been updated.",
            });
        } catch (error) {
            toast({
                variant: "destructive",
                title: "Error",
                description: "Failed to save configuration.",
            });
        }
    }

    if (isLoading) return <div className="p-10"><Loader2 className="animate-spin" /></div>;

    return (
        <div className="max-w-2xl mx-auto space-y-6">
            <div>
                <h2 className="text-3xl font-bold tracking-tight">Bot Configuration</h2>
                <p className="text-muted-foreground">Adjust risk parameters and trading mode.</p>
            </div>

            <Form {...form}>
                <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-8">

                    <FormField
                        control={form.control}
                        name="MODE"
                        render={({ field }) => (
                            <FormItem>
                                <FormLabel>Trading Mode</FormLabel>
                                <Select onValueChange={field.onChange} defaultValue={field.value} value={field.value}>
                                    <FormControl>
                                        <SelectTrigger>
                                            <SelectValue placeholder="Select mode" />
                                        </SelectTrigger>
                                    </FormControl>
                                    <SelectContent>
                                        <SelectItem value="PAPER">PAPER (Simulation)</SelectItem>
                                        <SelectItem value="LIVE">LIVE (Real Money)</SelectItem>
                                    </SelectContent>
                                </Select>
                                <FormDescription>
                                    Live mode requires API Keys in Environment Variables.
                                </FormDescription>
                                <FormMessage />
                            </FormItem>
                        )}
                    />

                    <div className="grid grid-cols-2 gap-4">
                        <FormField
                            control={form.control}
                            name="MAX_OPEN_POSITIONS"
                            render={({ field }) => (
                                <FormItem>
                                    <FormLabel>Max Open Positions</FormLabel>
                                    <FormControl>
                                        <Input type="number" {...field} />
                                    </FormControl>
                                    <FormMessage />
                                </FormItem>
                            )}
                        />
                        <FormField
                            control={form.control}
                            name="LEVERAGE_CAP"
                            render={({ field }) => (
                                <FormItem>
                                    <FormLabel>Leverage Cap (x)</FormLabel>
                                    <FormControl>
                                        <Input type="number" {...field} />
                                    </FormControl>
                                    <FormMessage />
                                </FormItem>
                            )}
                        />
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                        <FormField
                            control={form.control}
                            name="RISK_PER_TRADE_PCT"
                            render={({ field }) => (
                                <FormItem>
                                    <FormLabel>Risk Per Trade (%)</FormLabel>
                                    <FormControl>
                                        <Input type="number" step="0.1" {...field} />
                                    </FormControl>
                                    <FormMessage />
                                </FormItem>
                            )}
                        />
                        <FormField
                            control={form.control}
                            name="MAX_DAILY_LOSS_PCT"
                            render={({ field }) => (
                                <FormItem>
                                    <FormLabel>Daily Loss Limit (%)</FormLabel>
                                    <FormControl>
                                        <Input type="number" step="0.1" {...field} />
                                    </FormControl>
                                    <FormMessage />
                                </FormItem>
                            )}
                        />
                    </div>

                    <Alert>
                        <AlertTitle>Risk Warning</AlertTitle>
                        <AlertDescription>
                            Changing these values will affect the next trade signal. Existing positions are not modified.
                        </AlertDescription>
                    </Alert>

                    <Button type="submit" disabled={isPending}>
                        {isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                        Save Changes
                    </Button>
                </form>
            </Form>
        </div>
    );
}
