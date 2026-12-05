import { useEffect, useState } from "react";
import { Link, NavLink, Outlet, useLocation } from "react-router-dom";

import { navItems } from "../pages.js";
import StudyReminderBanner from "./StudyReminderBanner.jsx";

// See RequireAuth.jsx: true only for the local-demo dev server.
const LOCAL_DEMO =
  typeof __TIMEWISE_LOCAL_DEMO__ !== "undefined" && __TIMEWISE_LOCAL_DEMO__;

export default function Layout() {
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();

  // Close mobile navigation when the route changes.
  useEffect(() => {
    setMenuOpen(false);
  }, [location.pathname]);

  return (
    <div className="app">
      <header className="topbar">
        <NavLink to="/" className="brand">
          <span className="clock" aria-hidden="true" />
          <span>TimeWise</span>
        </NavLink>

        <div className="topbar-tools">
          {LOCAL_DEMO ? (
            <span className="profile">Demo workspace</span>
          ) : (
            <Link className="profile" to="/logout">Sign out</Link>
          )}

          <button
            type="button"
            className="menu-toggle"
            aria-controls="site-navigation"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((open) => !open)}
          >
            <span aria-hidden="true">{menuOpen ? "×" : "☰"}</span>
            <span>{menuOpen ? "Close" : "Menu"}</span>
          </button>
        </div>
      </header>

      <aside
        id="site-navigation"
        className={`sidebar${menuOpen ? " is-open" : ""}`}
      >
        <div className="nav-title">Navigation</div>

        <nav className="nav" aria-label="Main navigation">
          {navItems.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.end}
              onClick={() => setMenuOpen(false)}
              className={({ isActive }) => (isActive ? "active" : undefined)}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>

        {!LOCAL_DEMO && (
          <Link className="nav-signout" to="/logout">Sign out</Link>
        )}

        <div className="sidebar-footer">TimeWise · Preview</div>
      </aside>

      <main className="content" id="main-content">
        <StudyReminderBanner />
        <Outlet />
      </main>
    </div>
  );
}
