import { useApp } from "../context/AppContext";

export function TermsPage() {
  const { t } = useApp();

  const operatorName = (import.meta.env.VITE_OPERATOR_NAME || import.meta.env.VITE_SHOP_OWNER_NAME || "").trim();
  const operatorAddress = (import.meta.env.VITE_OPERATOR_ADDRESS || import.meta.env.VITE_SHOP_ADDRESS || "").trim();
  const contactEmail = (import.meta.env.VITE_CONTACT_EMAIL || "").trim();
  const grievanceContact = (import.meta.env.VITE_GRIEVANCE_CONTACT || "").trim();

  const hasOperatorDetails = Boolean(operatorName || operatorAddress || contactEmail || grievanceContact);

  return (
    <article className="card" style={{ maxWidth: 760, margin: "0 auto" }}>
      <h1>{t.terms.title}</h1>
      <p>{t.terms.intro}</p>
      <ul>
        {t.terms.points.map((pt, i) => (
          <li key={i} style={{ marginBottom: 8 }}>{pt}</li>
        ))}
      </ul>

      {hasOperatorDetails && (
        <section style={{ marginTop: 20 }}>
          <h2 style={{ fontSize: "1.15rem" }}>{t.terms.operatorHeading}</h2>
          <ul>
            {operatorName && (
              <li style={{ marginBottom: 6 }}>
                <strong>{t.terms.ownerLabel}:</strong> {operatorName}
              </li>
            )}
            {operatorAddress && (
              <li style={{ marginBottom: 6 }}>
                <strong>{t.terms.addressLabel}:</strong> {operatorAddress}
              </li>
            )}
            {contactEmail && (
              <li style={{ marginBottom: 6 }}>
                <strong>{t.terms.contactLabel}:</strong> {contactEmail}
              </li>
            )}
            {grievanceContact && (
              <li style={{ marginBottom: 6 }}>
                <strong>{t.terms.grievanceLabel}:</strong> {grievanceContact}
              </li>
            )}
          </ul>
        </section>
      )}
    </article>
  );
}
