import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, Product } from "../api/client";
import { useApp } from "../context/AppContext";

declare global {
  interface Window {
    Razorpay?: new (options: Record<string, unknown>) => { open: () => void };
  }
}

export function ShopPage() {
  const { lang, t, cart, addToCart, setCartQty, clearCart } = useApp();
  const navigate = useNavigate();

  const [products, setProducts] = useState<Product[]>([]);
  const [allProductsMap, setAllProductsMap] = useState<Record<string, Product>>({});
  const [categories, setCategories] = useState<string[]>([]);
  const [categoryLabels, setCategoryLabels] = useState<Record<string, string>>({});
  const [category, setCategory] = useState("All");
  const [razorpayEnabled, setRazorpayEnabled] = useState(false);

  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [address, setAddress] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getConfig().then((cfg) => setRazorpayEnabled(cfg.razorpay_enabled)).catch(() => {});
  }, []);

  useEffect(() => {
    api.getProducts(lang, "All")
      .then((res) => {
        setCategories(res.categories);
        setCategoryLabels(res.category_labels || {});
        const map: Record<string, Product> = {};
        res.products.forEach((p) => {
          map[p.product_id] = p;
        });
        setAllProductsMap(map);
        setProducts(
          category === "All" ? res.products : res.products.filter((p) => p.category === category)
        );
      })
      .catch(() => {});
  }, [lang, category]);

  const cartLines = Object.entries(cart)
    .filter(([pid, qty]) => qty > 0 && allProductsMap[pid])
    .map(([pid, qty]) => {
      const p = allProductsMap[pid];
      return {
        product_id: pid,
        name: p.name,
        qty,
        unit_price: p.price_inr,
        line_total: p.price_inr * qty,
      };
    });
  const total = cartLines.reduce((sum, l) => sum + l.line_total, 0);

  const handleCheckout = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cartLines.length) {
      setError(t.shop.emptyCart);
      return;
    }
    setSubmitting(true);
    setError(null);
    const items = cartLines.map((l) => ({ product_id: l.product_id, qty: l.qty }));
    const payload = { items, name, phone, email, address, language: lang };

    try {
      if (razorpayEnabled) {
        const rpOrder = await api.createRazorpayOrder(payload);
        if (!window.Razorpay) {
          await new Promise<void>((resolve, reject) => {
            const script = document.createElement("script");
            script.src = "https://checkout.razorpay.com/v1/checkout.js";
            script.onload = () => resolve();
            script.onerror = () => reject(new Error("Could not load payment gateway."));
            document.body.appendChild(script);
          });
        }
        const RazorpayCtor = window.Razorpay!;
        const instance = new RazorpayCtor({
          key: rpOrder.key_id,
          amount: rpOrder.amount,
          currency: rpOrder.currency,
          name: t.brand,
          order_id: rpOrder.razorpay_order_id,
          prefill: { name, email, contact: phone },
          handler: async (resp: {
            razorpay_order_id: string;
            razorpay_payment_id: string;
            razorpay_signature: string;
          }) => {
            const confirmed = await api.verifyRazorpayPayment({
              ...payload,
              razorpay_order_id: resp.razorpay_order_id,
              razorpay_payment_id: resp.razorpay_payment_id,
              razorpay_signature: resp.razorpay_signature,
            });
            clearCart();
            navigate(`/order/${confirmed.id}`);
          },
        });
        instance.open();
      } else {
        const created = await api.createOrder(payload);
        clearCart();
        navigate(`/order/${created.id}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not place order.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <h1>{t.shop.title}</h1>
      <p className="muted">{t.shop.subtitle}</p>

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 18 }} role="group" aria-label="Categories">
        {["All", ...categories].map((cat) => (
          <button
            key={cat}
            type="button"
            className={`btn ${category === cat ? "btn-primary" : ""}`}
            onClick={() => setCategory(cat)}
          >
            {cat === "All" ? t.shop.all : categoryLabels[cat] || cat}
          </button>
        ))}
      </div>

      <div className="grid-4" style={{ marginBottom: 28 }}>
        {products.map((p) => (
          <article key={p.product_id} className="card product-card">
            <img src={p.image_url} alt={p.name} className="product-img" />
            <div style={{ fontWeight: 700, fontSize: "1rem" }}>{p.name}</div>
            <div style={{ color: "var(--text)", fontWeight: 700, margin: "4px 0" }}>₹{p.price_inr}</div>
            <p className="muted" style={{ fontSize: "0.88rem", flexGrow: 1, marginTop: 0 }}>
              {p.description}
            </p>
            <button type="button" className="btn btn-full" onClick={() => addToCart(p.product_id)}>
              {t.shop.addToCart}
            </button>
          </article>
        ))}
      </div>

      <div className="grid-2" style={{ alignItems: "start" }}>
        <section className="card">
          <h2>{t.shop.cartTitle}</h2>
          {cartLines.length === 0 ? (
            <div className="alert" style={{ marginBottom: 0 }}>{t.shop.emptyCart}</div>
          ) : (
            <>
              <div className="table-wrapper" role="region" aria-label={t.shop.cartTitle} tabIndex={0}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>{t.shop.itemCol}</th>
                      <th>{t.shop.qty}</th>
                      <th>{t.shop.price}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cartLines.map((l) => (
                      <tr key={l.product_id}>
                        <td>{l.name}</td>
                        <td>
                          <div style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
                            <button
                              type="button"
                              className="btn"
                              style={{ minHeight: 34, padding: "2px 10px" }}
                              aria-label={`Decrease ${l.name}`}
                              onClick={() => setCartQty(l.product_id, l.qty - 1)}
                            >
                              -
                            </button>
                            <span>{l.qty}</span>
                            <button
                              type="button"
                              className="btn"
                              style={{ minHeight: 34, padding: "2px 10px" }}
                              aria-label={`Increase ${l.name}`}
                              onClick={() => setCartQty(l.product_id, l.qty + 1)}
                            >
                              +
                            </button>
                          </div>
                        </td>
                        <td>₹{l.line_total}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 14 }}>
                <strong style={{ fontSize: "1.1rem", color: "var(--text)" }}>
                  {t.shop.total}: ₹{total}
                </strong>
                <button type="button" className="btn" onClick={clearCart}>
                  {t.shop.clearCart}
                </button>
              </div>
            </>
          )}
        </section>

        <section className="card">
          <h2>{t.shop.checkoutTitle}</h2>
          {!razorpayEnabled && (
            <div className="alert">{t.shop.noOnlinePayment}</div>
          )}
          <form onSubmit={handleCheckout}>
            <div className="field">
              <label htmlFor="chk-name">{t.shop.name}</label>
              <input
                id="chk-name"
                type="text"
                className="input"
                autoComplete="name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                minLength={2}
              />
            </div>
            <div className="field">
              <label htmlFor="chk-phone">{t.shop.phone}</label>
              <input
                id="chk-phone"
                type="tel"
                className="input"
                autoComplete="tel"
                inputMode="tel"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                required
                minLength={7}
              />
            </div>
            <div className="field">
              <label htmlFor="chk-email">{t.shop.email}</label>
              <input
                id="chk-email"
                type="email"
                className="input"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="chk-addr">{t.shop.address}</label>
              <textarea
                id="chk-addr"
                className="input"
                autoComplete="street-address"
                rows={3}
                value={address}
                onChange={(e) => setAddress(e.target.value)}
                required
                minLength={8}
              />
            </div>
            {error && <div className="alert alert-danger">{error}</div>}
            <button type="submit" className="btn btn-primary btn-full" disabled={submitting || cartLines.length === 0}>
              {submitting ? t.shop.submitting : razorpayEnabled ? t.shop.payNow : t.shop.placeOrder}
            </button>
          </form>
        </section>
      </div>
    </div>
  );
}
