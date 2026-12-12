import { useEffect, useState } from "react";
import { Menu, MoonStar, Music2, Sun, X } from "lucide-react";

const links = [["discover", "Discover"], ["your-melody", "Your melody"], ["inside-melody", "How it works"], ["matches", "Matches"], ["melody-lab", "Lab"]];

export default function MelodyNav({ onToggleTheme }) {
  const isDarkMode = document.documentElement.dataset.theme !== "light";
  const [active, setActive] = useState("discover");
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    const sections = links.map(([id]) => document.getElementById(id)).filter(Boolean);
    const observer = new IntersectionObserver((entries) => {
      const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
      if (visible) setActive(visible.target.id);
    }, { rootMargin: "-30% 0px -55%", threshold: [0, 0.2, 0.6] });
    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, []);

  const goTo = (id) => {
    document.getElementById(id)?.scrollIntoView({ behavior: "smooth" });
    setMenuOpen(false);
  };

  return (
    <header className={`site-nav ${menuOpen ? "is-open" : ""}`}>
      <div className="site-nav__inner">
        <button className="nav-brand" type="button" onClick={() => goTo("discover")}>
          <Music2 size={18} strokeWidth={1.5} aria-hidden="true" />
          MelodyMatch
        </button>
        <nav className="nav-links" aria-label="Page sections">
          {links.map(([id, label]) => (
            <button type="button" key={id} className={active === id ? "is-active" : ""} aria-current={active === id ? "page" : undefined} onClick={() => goTo(id)}>
              {label}
            </button>
          ))}
        </nav>
        <div className="nav-tools">
          <button className="nav-icon" type="button" onClick={onToggleTheme} aria-label={`Switch to ${isDarkMode ? "light" : "dark"} theme`} title={`Switch to ${isDarkMode ? "light" : "dark"} theme`}>
            {isDarkMode ? <Sun size={16} strokeWidth={1.5} /> : <MoonStar size={16} strokeWidth={1.5} />}
          </button>
          <button className="nav-icon nav-menu" type="button" onClick={() => setMenuOpen((value) => !value)} aria-label={menuOpen ? "Close navigation" : "Open navigation"} aria-expanded={menuOpen}>
            {menuOpen ? <X size={16} strokeWidth={1.5} /> : <Menu size={16} strokeWidth={1.5} />}
          </button>
        </div>
      </div>
    </header>
  );
}
