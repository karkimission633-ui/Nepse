import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Admin Panel | NEPSE Simulator",
  description: "Administration panel for managing NEPSE Simulator users",
};

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-screen bg-gray-100 pb-10">
      <header className="bg-gray-900 text-white shadow-md">
        <div className="max-w-6xl mx-auto px-4 py-4 flex items-center justify-between">
          <div className="flex items-center gap-4">
            <h1 className="text-lg font-bold">NEPSE Sim — Admin</h1>
            <nav className="flex gap-3 text-sm">
              <a
                href="/admin"
                className="text-gray-300 hover:text-white transition-colors"
              >
                Users
              </a>
              <a
                href="/admin/audit"
                className="text-gray-300 hover:text-white transition-colors"
              >
                Activity Log
              </a>
            </nav>
          </div>
          <a
            href="/dashboard"
            className="text-sm text-gray-400 hover:text-white transition-colors"
          >
            ← Back to App
          </a>
        </div>
      </header>
      <main className="max-w-6xl mx-auto px-4 py-6">{children}</main>
    </div>
  );
}
