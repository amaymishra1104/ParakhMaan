'use client';

import React, { useState, useEffect } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { Shield, PlusCircle, LayoutDashboard, FileText, RefreshCw, BookOpen, Scale, ScanSearch, BarChart3 } from 'lucide-react';
import { api, defectApi } from '@/lib/api';
import AskRuleBookDrawer from '@/components/AskRuleBookDrawer';

const LEGAL_LINKS = [
  { href: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { href: '/inspections', label: 'All Inspections', icon: FileText },
  { href: '/inspections/new', label: 'New Inspection', icon: PlusCircle },
  { href: '/rules', label: 'Rules & Tools', icon: Scale },
];

const DEFECT_LINKS = [
  { href: '/defects', label: 'Defect Inspection', icon: ScanSearch },
  { href: '/defects/analytics', label: 'Defect Analytics', icon: BarChart3 },
];

const PUBLIC_ROUTES = new Set(['/', '/login', '/verify']);

export default function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [seeding, setSeeding] = useState(false);
  const [seedSuccess, setSeedSuccess] = useState(false);
  const [ragOpen, setRagOpen] = useState(false);
  const [activeUser, setActiveUser] = useState<{ full_name?: string; role?: string } | null>(null);

  useEffect(() => {
    const syncAuth = async () => {
      const token = typeof window !== 'undefined' ? localStorage.getItem('token') : null;
      const rawUser = typeof window !== 'undefined' ? localStorage.getItem('user') : null;

      if (!token) {
        setActiveUser(null);
        if (pathname && !PUBLIC_ROUTES.has(pathname)) {
          router.replace(`/login?reason=auth_required&next=${encodeURIComponent(pathname)}`);
        }
        return;
      }

      if (rawUser) {
        try {
          setActiveUser(JSON.parse(rawUser));
          return;
        } catch {
          // fall through to /auth/me lookup
        }
      }

      try {
        const me = await api.getMe();
        if (me) {
          localStorage.setItem('user', JSON.stringify(me));
          setActiveUser(me);
        }
      } catch {
        setActiveUser(null);
      }
    };

    syncAuth();
    window.addEventListener('storage', syncAuth);
    window.addEventListener('parakhmaan-auth-changed', syncAuth);
    return () => {
      window.removeEventListener('storage', syncAuth);
      window.removeEventListener('parakhmaan-auth-changed', syncAuth);
    };
  }, [pathname, router]);

  const isDefectMode = pathname.startsWith('/defects');
  const navLinks = isDefectMode ? DEFECT_LINKS : LEGAL_LINKS;

  const isActive = (href: string) => {
    if (isDefectMode) {
      if (href === '/defects') return pathname === '/defects' || (pathname.startsWith('/defects/') && !pathname.startsWith('/defects/analytics'));
      return pathname.startsWith(href);
    }
    return pathname === href || (href !== '/dashboard' && pathname.startsWith(href) && href !== '/inspections');
  };

  const handleSeed = async () => {
    setSeeding(true);
    try {
      await (isDefectMode ? defectApi.seedDemoData() : api.seedDemoData());
      setSeedSuccess(true);
      setTimeout(() => setSeedSuccess(false), 3000);
      window.location.reload();
    } catch (e) {
      console.error(e);
    } finally {
      setSeeding(false);
    }
  };

  return (
    <>
      <header className="sticky top-0 z-40 bg-white border-b border-[#e6e6e6]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16 gap-3">
            {/* Brand / Logo */}
            <div className="flex items-center gap-3">
              <div
                className={`flex items-center justify-center w-10 h-10 rounded-lg text-white shadow-sm ${
                  isDefectMode ? 'bg-[#6b21a8]' : 'bg-[#0075de]'
                }`}
              >
                {isDefectMode ? <ScanSearch className="w-5 h-5" /> : <Shield className="w-5 h-5" />}
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-extrabold text-base text-[#000000] tracking-tight">
                    ParakhMaan
                  </span>
                  <span
                    className={`text-[10px] uppercase font-bold px-2 py-0.5 rounded-full bg-[#f6f5f4] border border-[#e6e6e6] ${
                      isDefectMode ? 'text-[#6b21a8]' : 'text-[#0075de]'
                    }`}
                  >
                    {isDefectMode ? 'Quality Inspection' : 'Legal Metrology'}
                  </span>
                </div>
                <p className="text-xs text-[#615d59]">
                  {isDefectMode ? 'Manufacturing • Surface & Packaging QC' : 'Govt of India • Compliance Platform'}
                </p>
              </div>
            </div>

            {/* Navigation Items */}
            <nav className="hidden md:flex items-center gap-1">
              {navLinks.map((link) => {
                const Icon = link.icon;
                const active = isActive(link.href);
                return (
                  <Link
                    key={link.href}
                    href={link.href}
                    className={`flex items-center gap-2 px-3.5 py-1.5 rounded-md text-xs font-medium transition-colors ${
                      active
                        ? `bg-[#f6f5f4] font-semibold border border-[#e6e6e6] ${isDefectMode ? 'text-[#6b21a8]' : 'text-[#0075de]'}`
                        : 'text-[#31302e] hover:bg-[#f6f5f4] hover:text-[#000000]'
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    {link.label}
                  </Link>
                );
              })}
            </nav>

            {/* Action Tools & Officer Profile */}
            <div className="flex items-center gap-2.5">
              {/* Mode switch */}
              <div className="hidden sm:flex items-center rounded-full border border-[#e6e6e6] bg-[#f6f5f4] p-0.5 text-[11px] font-semibold">
                <Link
                  href="/dashboard"
                  className={`px-2.5 py-1 rounded-full transition-colors ${
                    !isDefectMode ? 'bg-white text-[#0075de] shadow-xs' : 'text-[#615d59] hover:text-[#000000]'
                  }`}
                >
                  Legal Metrology
                </Link>
                <Link
                  href="/defects"
                  className={`px-2.5 py-1 rounded-full transition-colors ${
                    isDefectMode ? 'bg-white text-[#6b21a8] shadow-xs' : 'text-[#615d59] hover:text-[#000000]'
                  }`}
                >
                  Defect Inspection
                </Link>
              </div>

              {!isDefectMode && (
                <button
                  onClick={() => setRagOpen(true)}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold bg-blue-50 text-[#0075de] border border-blue-200 hover:bg-blue-100 transition-all shadow-xs"
                  title="Ask the Legal Metrology Rule Book AI"
                >
                  <BookOpen className="w-3.5 h-3.5 text-[#0075de]" />
                  <span className="hidden xl:inline">Ask Rule Book</span>
                </button>
              )}

              <button
                onClick={handleSeed}
                disabled={seeding}
                className="hidden lg:flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium bg-[#f6f5f4] text-[#31302e] border border-[#e6e6e6] hover:bg-white transition-all shadow-xs"
                title={isDefectMode ? 'Load synthetic defect samples' : 'Load demo test packages'}
              >
                <RefreshCw className={`w-3.5 h-3.5 text-[#0075de] ${seeding ? 'animate-spin' : ''}`} />
                <span>{seeding ? 'Seeding...' : seedSuccess ? 'Seeded!' : 'Load Demo Data'}</span>
              </button>

              {/* Officer Badge / Switch Role Link */}
              <Link
                href="/login"
                className="flex items-center gap-2.5 pl-2 border-l border-[#e6e6e6] hover:opacity-80 transition-opacity"
                title="Sign in or switch RBAC officer role"
              >
                <div className="w-8 h-8 rounded-full bg-[#213183] text-white flex items-center justify-center font-bold text-xs">
                  {activeUser?.role ? activeUser.role.slice(0, 2) : '--'}
                </div>
                <div className="hidden xl:block text-left">
                  <p className="text-xs font-semibold text-[#000000] leading-none">
                    {activeUser?.full_name || 'Not signed in'}
                  </p>
                  <p className="text-[10px] text-[#615d59] leading-tight">
                    {activeUser?.role ? `Role: ${activeUser.role}` : 'Sign in required'}
                  </p>
                </div>
              </Link>
            </div>
          </div>
        </div>
      </header>

      {/* RAG Rule Book Drawer */}
      <AskRuleBookDrawer isOpen={ragOpen} onClose={() => setRagOpen(false)} />
    </>
  );
}
