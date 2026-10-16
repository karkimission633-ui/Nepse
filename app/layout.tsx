import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NEPSE Simulator",
  description:
    "Practice trading NEPSE stocks with virtual money using real prices",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased min-h-screen bg-gray-50 text-gray-900">
        {children}
        <footer className="fixed bottom-0 left-0 right-0 bg-amber-50 border-t border-amber-200 text-amber-800 text-xs text-center py-1.5 z-50">
          Simulated trading with virtual money. Not financial advice.
        </footer>
      </body>
    </html>
  );
}
