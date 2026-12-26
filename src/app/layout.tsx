import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'Trae',
  description: 'Personal site of Trae, software engineer.',
};

export default function RootLayout({ children }: LayoutProps<'/'>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
