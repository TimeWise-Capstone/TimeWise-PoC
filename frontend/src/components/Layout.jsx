import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";

import { navItems } from "../pages.js";
import StudyReminderBanner from "./StudyReminderBanner.jsx";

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
          <span className="profile">Demo workspace</span>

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

        <div className="sidebar-footer">TimeWise · Preview</div>
      </aside>

      <main className="content" id="main-content">
        <StudyReminderBanner />
        <Outlet />
      </main>
    </div>
  );
}
