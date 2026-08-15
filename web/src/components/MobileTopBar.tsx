import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

/**
 * MobileTopBar — sticky top bar for mobile screens.
 *
 * Matches design/wireframes/android.md Home layout:
 *   [Home Server]  🔍  👤
 *
 * Shows the server display name on the left, search icon, and
 * profile avatar on the right. Hidden on pushed screens (album
 * detail, now playing) which show a back-chevron instead.
 */
export default function MobileTopBar() {
  const { serverIdentity, username } = useAuth();
  const navigate = useNavigate();

  return (
    <div className="mobile-top-bar">
      <span className="mobile-top-server">
        {serverIdentity?.display_name ?? "TrackHarbor"}
      </span>
      <div className="mobile-top-actions">
        <button
          className="mobile-top-btn"
          onClick={() => navigate("/search")}
          aria-label="Search"
        >
          🔍
        </button>
        <Link to="/settings" className="mobile-top-btn" aria-label="Profile">
          {username ? username.charAt(0).toUpperCase() : "👤"}
        </Link>
      </div>
    </div>
  );
}
