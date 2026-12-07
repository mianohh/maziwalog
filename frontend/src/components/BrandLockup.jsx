export default function BrandLockup({ cooler, county, compact = false }) {
  const context = cooler
    ? `${cooler}${county ? ` · ${county} County` : ""}`
    : "For dairy coolers";

  return (
    <span className={`brand-lockup${compact ? " brand-lockup-compact" : ""}`}>
      <img className="brand-can" src="/logo-mark.png" alt="" />
      <span className="brand-copy">
        <span className="brand-wordmark">MaziwaLog</span>
        <span className="brand-context">{context}</span>
      </span>
    </span>
  );
}
