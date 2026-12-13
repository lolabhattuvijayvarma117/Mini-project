import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, ChatReply, TopicItem } from "../api/client";
import { ChartBasisChips } from "../components/ChartBasisChips";
import { StoredChatMessage, useApp } from "../context/AppContext";

function buildSummary(messages: StoredChatMessage[]): string {
  if (messages.length <= 6) return "";
  const older = messages.slice(0, -6);
  const snippet = older
    .map((m) => `${m.role === "user" ? "Q" : "A"}: ${m.content.replace(/\s+/g, " ").trim().slice(0, 90)}`)
    .join(" | ");
  return snippet.slice(0, 580);
}

export function ChatPage() {
  const {
    lang,
    t,
    birth,
    chartResp,
    setOnboardingOpen,
    chatMessages,
    setChatMessages,
    clearChat,
    addToCart,
  } = useApp();

  const [topics, setTopics] = useState<TopicItem[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [streamingContent, setStreamingContent] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [failedText, setFailedText] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    api.getTopics(lang).then((res) => setTopics(res.topics)).catch(() => {});
  }, [lang]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatMessages, sending, streamingContent]);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const stopGenerating = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    if (streamingContent.trim()) {
      const partial = streamingContent.trim();
      setChatMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: partial,
          reply: { role: "assistant", content: partial, chips: [] },
        },
      ]);
    }
    setStreamingContent("");
    setSending(false);
  };

  const sendMessage = async (text: string, opts?: { skipAppendUser?: boolean }) => {
    const clean = text.trim().slice(0, 500);
    if (!clean || !birth || sending) return;
    setError(null);
    setFailedText(null);
    if (!opts?.skipAppendUser) {
      setInput("");
    }

    const baseMessages = opts?.skipAppendUser
      ? chatMessages
      : [
          ...chatMessages,
          {
            id: `u-${Date.now()}`,
            role: "user" as const,
            content: clean,
          },
        ];

    const historyMessages = opts?.skipAppendUser ? chatMessages.slice(0, -1) : chatMessages;
    const prior = historyMessages
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content.slice(0, 500) }));
    const summary = buildSummary(historyMessages);

    if (!opts?.skipAppendUser) {
      setChatMessages(baseMessages);
    }

    setSending(true);
    setStreamingContent("");
    const controller = new AbortController();
    abortRef.current = controller;

    let assembled = "";
    try {
      await api.streamChat(
        {
          birth,
          message: clean,
          history: prior,
          summary: summary || undefined,
          lang,
        },
        {
          signal: controller.signal,
          onDelta: (delta) => {
            assembled += delta;
            setStreamingContent(assembled);
          },
          onReplace: (content) => {
            assembled = content;
            setStreamingContent(content);
          },
          onDone: (reply: ChatReply) => {
            const finalText = reply.content || assembled;
            const botMsg: StoredChatMessage = {
              id: `a-${Date.now()}`,
              role: "assistant",
              content: finalText,
              reply: { ...reply, content: finalText },
            };
            setChatMessages((prev) => [...prev, botMsg]);
            setStreamingContent("");
          },
        }
      );
    } catch (err) {
      if ((err as Error)?.name === "AbortError") {
        return;
      }
      const status = (err as Error & { status?: number })?.status;
      if (status === 429) {
        setError(t.chat.rateLimited);
      } else {
        setError(t.chat.tryAgainShortly);
      }
      setFailedText(clean);
      setStreamingContent("");
    } finally {
      abortRef.current = null;
      setSending(false);
    }
  };

  const handleCopy = async (id: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => {
        setCopiedId((cur) => (cur === id ? null : cur));
      }, 2000);
    } catch {
      /* clipboard permission denied or unavailable */
    }
  };

  const handleNewChat = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setSending(false);
    setStreamingContent("");
    setError(null);
    setFailedText(null);
    clearChat();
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
        <button type="button" className="btn" onClick={handleNewChat}>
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
              <div>
                <div className="alert alert-calm" style={{ marginBottom: 0 }}>
                  {m.reply.content}
                </div>
                <div className="chat-actions">
                  <button
                    type="button"
                    className="chat-action-btn"
                    onClick={() => void handleCopy(m.id, m.reply?.content || m.content)}
                  >
                    {copiedId === m.id ? t.chat.copied : t.chat.copy}
                  </button>
                </div>
              </div>
            ) : (
              <div>
                {m.reply?.warnings?.map((w, idx) => (
                  <div key={idx} className="alert alert-warn">
                    {w}
                  </div>
                ))}

                <div style={{ whiteSpace: "pre-wrap", lineHeight: 1.65 }}>
                  {m.reply?.content || m.content}
                </div>

                {m.reply?.suggestions && m.reply.suggestions.length > 0 && (
                  <div className="chip-row" style={{ marginTop: 12 }}>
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
                )}

                <ChartBasisChips chips={m.reply?.chips} />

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

                <div className="chat-actions">
                  <button
                    type="button"
                    className="chat-action-btn"
                    onClick={() => void handleCopy(m.id, m.reply?.content || m.content)}
                  >
                    {copiedId === m.id ? t.chat.copied : t.chat.copy}
                  </button>
                </div>
              </div>
            )}
          </div>
        ))}

        {sending && (
          <div className="chat-bubble chat-assistant" role="status">
            {streamingContent ? (
              <div style={{ whiteSpace: "pre-wrap", lineHeight: 1.65 }}>{streamingContent}</div>
            ) : (
              <div className="muted">{t.chat.typing}</div>
            )}
            <div className="chat-actions">
              <button type="button" className="chat-action-btn" onClick={stopGenerating}>
                {t.chat.stopGenerating}
              </button>
            </div>
          </div>
        )}

        {error && (
          <div className="alert alert-calm" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
            <span>{error}</span>
            {failedText && !sending && (
              <button
                type="button"
                className="btn"
                onClick={() => void sendMessage(failedText, { skipAppendUser: true })}
              >
                {t.chat.retry}
              </button>
            )}
          </div>
        )}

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
