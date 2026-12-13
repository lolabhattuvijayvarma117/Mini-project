import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, TopicItem } from "../api/client";
import { RuleChips, RulesUsedPanel, SourcesSection } from "../components/RuleChips";
import { StoredChatMessage, useApp } from "../context/AppContext";

export function ChatPage() {
  const {
    lang,
    t,
    birth,
    chartResp,
    setOnboardingOpen,
    chatMessages,
    setChatMessages,
    latestTopics,
    setLatestTopics,
    clearChat,
    addToCart,
  } = useApp();

  const [topics, setTopics] = useState<TopicItem[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    api.getTopics(lang).then((res) => setTopics(res.topics)).catch(() => {});
  }, [lang]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatMessages, sending]);

  const sendMessage = async (text: string) => {
    const clean = text.trim();
    if (!clean || !birth || sending) return;
    setError(null);
    setInput("");

    const userMsg: StoredChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: clean,
    };
    const prior = chatMessages
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content.slice(0, 500) }));
    setChatMessages((prev) => [...prev, userMsg]);
    setSending(true);

    try {
      const reply = await api.sendChat({
        birth,
        message: clean,
        history: prior,
        latest_topics: latestTopics,
        lang,
      });
      if (reply.latest_topics) {
        setLatestTopics(reply.latest_topics);
      }
      const botMsg: StoredChatMessage = {
        id: `a-${Date.now()}`,
        role: "assistant",
        content: reply.content,
        reply,
      };
      setChatMessages((prev) => [...prev, botMsg]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach server.");
    } finally {
      setSending(false);
    }
  };

  if (!birth) {
    return (
      <div className="card">
        <h1>{t.chat.title}</h1>
        <p>{t.chat.setupFirst}</p>
        <button type="button" className="btn btn-primary" onClick={() => setOnboardingOpen(true)}>
          {t.chat.setupBtn}
        </button>
      </div>
    );
  }

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
        <div>
          <h1 style={{ marginBottom: 4 }}>{t.chat.title}</h1>
          <p className="muted" style={{ margin: 0 }}>{t.chat.subtitle}</p>
        </div>
        <button type="button" className="btn" onClick={clearChat}>
          {t.chat.newChat}
        </button>
      </div>

      {chartResp && !chartResp.chart.time_known && (
        <div className="alert alert-warn">{t.chat.unknownTimeNotice}</div>
      )}

      {chatMessages.length === 0 && (
        <section aria-label={t.chat.topicsTitle} style={{ marginBottom: 20 }}>
          <h2 style={{ fontSize: "1.1rem", marginBottom: 12 }}>{t.chat.topicsTitle}</h2>
          <div className="grid-3">
            {topics.map((topic) => (
              <div key={topic.id} className="card card-hover">
                <h3 style={{ fontSize: "1rem", marginBottom: 10 }}>{topic.label}</h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {topic.questions.map((q) => (
                    <button
                      key={q}
                      type="button"
                      className="chip-btn"
                      onClick={() => void sendMessage(q)}
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="chat-thread" aria-live="polite">
        {chatMessages.map((m) => (
          <div
            key={m.id}
            className={`chat-bubble ${m.role === "user" ? "chat-user" : "chat-assistant"}`}
          >
            {m.role === "user" ? (
              <div>{m.content}</div>
            ) : m.reply?.is_referral ? (
              <div className="alert alert-danger" style={{ marginBottom: 0 }}>
                {m.reply.content}
              </div>
            ) : m.reply?.suggestions ? (
              <div>
                <p style={{ marginTop: 0 }}>{m.reply.content}</p>
                <div className="chip-row">
                  {m.reply.suggestions.map((sug) => (
                    <button
                      key={sug}
                      type="button"
                      className="chip-btn"
                      onClick={() => void sendMessage(sug)}
                    >
                      {sug}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <div>
                {m.reply?.warnings?.map((w, idx) => (
                  <div key={idx} className="alert alert-warn">
                    {w}
                  </div>
                ))}
                {(m.reply?.sentences || []).map((s, idx) => (
                  <div key={idx} className="sentence-card">
                    <div>{s.text}</div>
                    <RuleChips ruleIds={s.rule_ids} rules={m.reply?.picked} />
                  </div>
                ))}
                {m.reply?.picked && <RulesUsedPanel rules={m.reply.picked} />}
                <SourcesSection sources={m.reply?.sources} />

                {m.reply?.related && m.reply.related.length > 0 && (
                  <div style={{ marginTop: 14 }}>
                    <h4 style={{ fontSize: "0.92rem", marginBottom: 8 }}>{t.chat.relatedItems}</h4>
                    <div className="grid-3">
                      {m.reply.related.map((p) => (
                        <div key={p.product_id} className="card product-card">
                          <img src={p.image_url} alt={p.name} className="product-img" />
                          <div style={{ fontWeight: 700 }}>{p.name}</div>
                          <div style={{ color: "var(--text)", fontWeight: 700, margin: "4px 0" }}>₹{p.price_inr}</div>
                          <p className="muted" style={{ fontSize: "0.85rem", flexGrow: 1 }}>{p.description}</p>
                          <div style={{ display: "flex", gap: 8 }}>
                            <button
                              type="button"
                              className="btn"
                              style={{ flex: 1 }}
                              onClick={() => addToCart(p.product_id)}
                            >
                              {t.shop.addToCart}
                            </button>
                            <Link to="/shop" className="btn">
                              {t.nav.shop}
                            </Link>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}

        {sending && (
          <div className="chat-bubble chat-assistant muted" role="status">
            {t.chat.typing}
          </div>
        )}
        {error && <div className="alert alert-danger">{error}</div>}
        <div ref={bottomRef} />
      </div>

      <form
        className="chat-composer"
        onSubmit={(e) => {
          e.preventDefault();
          void sendMessage(input);
        }}
      >
        <input
          type="text"
          className="input"
          value={input}
          maxLength={500}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && e.nativeEvent.isComposing) {
              e.preventDefault();
            }
          }}
          placeholder={t.chat.placeholder}
          aria-label={t.chat.placeholder}
          style={{ border: 0, background: "transparent" }}
        />
        <button type="submit" className="btn btn-primary" disabled={sending || !input.trim()}>
          {t.chat.send}
        </button>
      </form>
    </div>
  );
}
