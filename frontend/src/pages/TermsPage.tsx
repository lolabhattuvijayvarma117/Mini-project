import { useApp } from "../context/AppContext";

export function TermsPage() {
  const { t } = useApp();

  const ownerName = (import.meta.env.VITE_SHOP_OWNER_NAME || "").trim();
  const shopAddress = (import.meta.env.VITE_SHOP_ADDRESS || "").trim();
  const contactEmail = (import.meta.env.VITE_CONTACT_EMAIL || "").trim();
  const grievanceContact = (import.meta.env.VITE_GRIEVANCE_CONTACT || "").trim();
  const shippingPolicy = (import.meta.env.VITE_SHIPPING_POLICY || "").trim();
  const cancellationPolicy = (import.meta.env.VITE_CANCELLATION_POLICY || "").trim();
  const refundPolicy = (import.meta.env.VITE_REFUND_POLICY || "").trim();

  const hasOperatorDetails = Boolean(ownerName || shopAddress || contactEmail || grievanceContact);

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
            {ownerName && (
              <li style={{ marginBottom: 6 }}>
                <strong>{t.terms.ownerLabel}:</strong> {ownerName}
              </li>
            )}
            {shopAddress && (
              <li style={{ marginBottom: 6 }}>
                <strong>{t.terms.addressLabel}:</strong> {shopAddress}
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

      {shippingPolicy && (
        <section style={{ marginTop: 18 }}>
          <h2 style={{ fontSize: "1.1rem" }}>{t.terms.shippingHeading}</h2>
          <p>{shippingPolicy}</p>
        </section>
      )}

      {cancellationPolicy && (
        <section style={{ marginTop: 18 }}>
          <h2 style={{ fontSize: "1.1rem" }}>{t.terms.cancellationHeading}</h2>
          <p>{cancellationPolicy}</p>
        </section>
      )}

      {refundPolicy && (
        <section style={{ marginTop: 18 }}>
          <h2 style={{ fontSize: "1.1rem" }}>{t.terms.refundHeading}</h2>
          <p>{refundPolicy}</p>
        </section>
      )}
    </article>
  );
}
