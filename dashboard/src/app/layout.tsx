import type { Metadata, Viewport } from "next";
import "./globals.css";
import Providers from "./providers";
import Nav from "@/components/Nav";

export const metadata: Metadata = {
  title: "LaunchPAD",
  description: "Your job search, paced across the day",
  icons: { icon: "/icon.svg" },
};
export const viewport: Viewport = { themeColor: "#FFFCF4" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-AU">
      <body>
        <Providers>
          <Nav />
          <main className="grid-bg min-h-[calc(100vh-104px)]">
            <div className="mx-auto max-w-page px-5 pb-28 pt-8 sm:px-8 lg:pb-16 lg:pt-10">{children}</div>
          </main>
        </Providers>
      </body>
    </html>
  );
}
