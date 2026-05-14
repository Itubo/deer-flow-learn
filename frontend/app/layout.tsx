import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Chatbox",
  description: "A two-column chatbox interface built with Next.js and shadcn/ui.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh-CN">
      <body>{children}</body>
    </html>
  );
}
