"use client";

import { Inter } from "next/font/google";
import "./globals.css";
import { Header } from "@/components/Header";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster } from 'sonner';
import { cn } from "@/lib/utils";
import React from "react";

const inter = Inter({ subsets: ["latin"] });

const queryClient = new QueryClient();

export default function RootLayout({
    children,
}: Readonly<{
    children: React.ReactNode;
}>) {
    return (
        <html lang="en">
            <body className={cn("min-h-screen bg-background font-sans antialiased", inter.className)}>
                <QueryClientProvider client={queryClient}>
                    <div className="relative flex min-h-screen flex-col">
                        <Header />
                        <div className="flex-1 bg-muted/20">
                            <div className="container py-6">
                                {children}
                            </div>
                        </div>
                    </div>
                    <Toaster richColors position="top-right" />
                </QueryClientProvider>
            </body>
        </html>
    );
}
