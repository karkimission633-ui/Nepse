"use client";

import { createClient } from "@/lib/supabase/client";
import { useRouter } from "next/navigation";

interface DashboardClientProps {
  username: string;
  displayName: string;
  role: string;
  cash: number;
  startingCash: number;
}

export default function DashboardClient({
  displayName,
  role,
  cash,
  startingCash,
}: DashboardClientProps) {
  const router = useRouter();

  async function handleSignOut() {
    const supabase = createClient();
    await supabase.auth.signOut();
    router.push("/login");
    router.refresh();
  }

  const formatCash = (amount: number) => {
    return `Rs ${Number(amount).toLocaleString("en-NP", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}`;
  };

  return (
    <div className="min-h-screen bg-gray-50 pb-10">
      {/* Header */}
      <header className="bg-white shadow-sm border-b border-gray-200">
        <div className="max-w-5xl mx-auto px-4 py-4 flex items-center justify-between">
          <div>
            <h1 className="text-xl font-bold text-gray-900">
              NEPSE Simulator
            </h1>
          </div>
          <div className="flex items-center gap-4">
            {role === "admin" && (
              <a
                href="/admin"
                className="text-sm text-blue-600 hover:text-blue-800 underline"
              >
                Admin Panel
              </a>
            )}
            <span className="text-sm text-gray-500">{displayName}</span>
            <button
              id="sign-out-btn"
              onClick={handleSignOut}
              className="text-sm text-red-600 hover:text-red-800"
            >
              Sign Out
            </button>
          </div>
        </div>
      </header>

      {/* Main content */}
      <main className="max-w-5xl mx-auto px-4 py-8">
        <div className="bg-white rounded-lg shadow-md p-6 mb-6">
          <h2 className="text-lg font-semibold text-gray-800 mb-4">
            Welcome, {displayName}
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="bg-gray-50 rounded-lg p-4">
              <p className="text-sm text-gray-500">Cash Balance</p>
              <p className="text-2xl font-bold text-gray-900">
                {formatCash(cash)}
              </p>
            </div>
            <div className="bg-gray-50 rounded-lg p-4">
              <p className="text-sm text-gray-500">Starting Balance</p>
              <p className="text-2xl font-bold text-gray-600">
                {formatCash(startingCash)}
              </p>
            </div>
            <div className="bg-gray-50 rounded-lg p-4">
              <p className="text-sm text-gray-500">Account Status</p>
              <p className="text-2xl font-bold text-green-600">Active</p>
            </div>
          </div>
        </div>

        {/* Placeholder sections */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="bg-white rounded-lg shadow-md p-6">
            <h3 className="text-md font-semibold text-gray-700 mb-2">
              Portfolio
            </h3>
            <p className="text-sm text-gray-400">
              Coming in a later phase. Your holdings will appear here.
            </p>
          </div>
          <div className="bg-white rounded-lg shadow-md p-6">
            <h3 className="text-md font-semibold text-gray-700 mb-2">
              Recent Orders
            </h3>
            <p className="text-sm text-gray-400">
              Coming in a later phase. Your order history will appear here.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
