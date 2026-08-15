import { useNavigate } from "react-router-dom";

/**
 * MobileBackBar — top bar for pushed mobile screens (album detail,
 * now playing, profile, etc.) that replaces the tab bar with a
 * back-chevron, matching the Android wireframe.
 *
 *   ‹  [optional title]
 */
interface MobileBackBarProps {
  title?: string;
  onBack?: () => void;
}

export default function MobileBackBar({ title, onBack }: MobileBackBarProps) {
  const navigate = useNavigate();
  const handleBack = () => {
    if (onBack) onBack();
    else navigate(-1);
  };

  return (
    <div className="mobile-back-bar">
      <button className="mobile-back-btn" onClick={handleBack} aria-label="Back">
        ‹
      </button>
      {title && <span className="mobile-back-title">{title}</span>}
    </div>
  );
}
