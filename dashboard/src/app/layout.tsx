import type { Metadata, Viewport } from "next";
import "./globals.css";
import Providers from "./providers";
import Nav from "@/components/Nav";

export const metadata: Metadata = {
  title: "LaunchPAD",
  description: "Your job search, paced across the day",
  icons: { icon: "/icon.svg" },
};
export const viewport: Viewport = { themeColor: "#0A1024" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-AU">
      <body>
        <Providers>
          <div className="lg:flex">
            <Nav />
            <main className="min-w-0 flex-1">
              <div className="mx-auto max-w-page px-5 pb-28 pt-7 sm:px-8 lg:px-10 lg:pb-16 lg:pt-8">{children}</div>
            </main>
          </div>
        </Providers>
      </body>
    </html>
  );
}
