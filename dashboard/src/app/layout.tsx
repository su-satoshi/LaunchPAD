import type { Metadata } from "next";
import "./globals.css";
import Providers from "./providers";
import Nav from "@/components/Nav";

export const metadata: Metadata = {
  title: "LaunchPAD",
  description: "Your job search, paced across the day",
  icons: { icon: "/icon.svg" },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-AU">
      <body>
        <Providers>
          <Nav />
          <main className="mx-auto max-w-page px-5 pb-24 pt-8 sm:px-8">{children}</main>
        </Providers>
      </body>
    </html>
  );
}
