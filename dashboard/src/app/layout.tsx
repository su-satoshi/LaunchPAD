import type { Metadata, Viewport } from "next";
import "./globals.css";
import Providers from "./providers";
import Nav from "@/components/Nav";
import AuthGate from "@/components/AuthGate";

export const metadata: Metadata = {
  title: "LaunchPAD",
  description: "Your job search, paced across the day",
  icons: { icon: "/icon.png", apple: "/apple-touch-icon.png" },
};
export const viewport: Viewport = { themeColor: "#0C0B10" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-AU">
      <body>
        <Providers>
          <AuthGate>
            <Nav />
            <main className="min-w-0 lg:pl-[244px]">
              <div className="mx-auto max-w-page px-5 pb-20 pt-7 sm:px-8 lg:px-10 lg:pt-9">{children}</div>
            </main>
          </AuthGate>
        </Providers>
      </body>
    </html>
  );
}
