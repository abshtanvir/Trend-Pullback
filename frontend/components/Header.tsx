"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { AlertTriangle, Power } from "lucide-react";
import { useConfig, useBotAction } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
    DialogFooter,
    DialogClose
} from "@/components/ui/dialog";

export function Header() {
    const pathname = usePathname();
    const { data: config } = useConfig();
    const { mutate: botAction } = useBotAction();

    const isLive = config?.MODE === "LIVE";

    const handlePanicStop = () => {
        botAction("stop");
        alert("STOP COMMAND SENT!");
    };

    const navItems = [
        { href: "/", label: "Dashboard" },
        { href: "/activity", label: "Activity" },
        { href: "/trades", label: "History" },
        { href: "/fills", label: "Fills" },
        { href: "/positions", label: "Positions" },
        { href: "/config", label: "Config" },
    ];

    return (
        <header className="border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60">
            <div className="container flex h-14 items-center">
                <div className="mr-4 flex gap-2 font-bold">
                    <span>CryptoBot</span>
                    {config ? (
                        <Badge variant={isLive ? "destructive" : "secondary"} className={cn("ml-2", isLive ? "bg-red-600 animate-pulse" : "bg-blue-600 text-white")}>
                            {config.MODE}
                        </Badge>
                    ) : (
                        <Badge variant="outline" className="ml-2">LOADING</Badge>
                    )}
                </div>

                <nav className="flex items-center space-x-6 text-sm font-medium">
                    {navItems.map((item) => (
                        <Link
                            key={item.href}
                            href={item.href}
                            className={cn(
                                "transition-colors hover:text-foreground/80",
                                pathname === item.href ? "text-foreground" : "text-foreground/60"
                            )}
                        >
                            {item.label}
                        </Link>
                    ))}
                </nav>

                <div className="ml-auto flex items-center space-x-2">
                    <Dialog>
                        <DialogTrigger asChild>
                            <Button variant="destructive" size="sm" className="hidden md:flex">
                                <AlertTriangle className="mr-2 h-4 w-4" />
                                STOP BOT
                            </Button>
                        </DialogTrigger>
                        <DialogContent>
                            <DialogHeader>
                                <DialogTitle>EMERGENCY STOP</DialogTitle>
                                <DialogDescription>
                                    Are you sure you want to kill the bot process? This will stop all new strategy execution.
                                    Open positions may remain open!
                                </DialogDescription>
                            </DialogHeader>
                            <DialogFooter>
                                <DialogClose asChild>
                                    <Button variant="outline">Cancel</Button>
                                </DialogClose>
                                <Button variant="destructive" onClick={handlePanicStop}>CONFIRM STOP</Button>
                            </DialogFooter>
                        </DialogContent>
                    </Dialog>
                </div>
            </div>
        </header>
    );
}
