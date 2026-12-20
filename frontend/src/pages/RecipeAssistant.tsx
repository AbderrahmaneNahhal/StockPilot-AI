import { useRef, useState } from "react";
import { BookOpen, Send, Sparkles, ShieldCheck, RotateCcw } from "lucide-react";
import { api } from "../services/client";
import "./recipe-assistant.css";

type Choice = { id: string; label: string; reference?: string | null };
type Fact = { amount: string; unit: string; snapshot_id: string; revision: string; observed_at: string };
type Passage = { evidence_id: string; source_id: string; revision: string; section: string; start: number; end: number; excerpt: string };
type Answer = {
  request_id: string;
  conversation_id?: string;
  interrupted?: boolean;
  stage?: "clarification" | "complete";
  tool_calls?: number;
  mode_used: "generative" | "extractive" | "clarification" | "abstention";
  status: string;
  text: string;
  intent: { language: string };
  choices: Choice[];
  discriminator?: "product" | "packaging" | "location" | "policy" | "question" | null;
  fallback_reason?: string | null;
  result?: { clarification?: { turn_id: string } | null; parts: { topic: string; status: string; evidence: { facts: Fact[]; passages: Passage[] } }[] } | null;
};
type Exchange = { question: string; answer?: Answer; error?: string };
type Selection = { reference?: string; packaging_id?: string; location_id?: string; turn_id?: string; choice_id?: string };
const agentRecipe = import.meta.env.VITE_AGENT_RECIPE === "true";
const examples = [
  "Combien de stylos ECOLE-STY-1 sont disponibles au Nord ?",
  "Je souhaite acheter trois cartons ECOLE-STY-1, combien cela représente-t-il en pièces ?",
  "هل يمكن إرجاع الدفاتر ECOLE-CAH-1 بعد فتح التغليف؟",
  "Wach n9der nrje3 cahier ECOLE-CAH-1 ila 7ellit emballage ?",
];
const modes: Record<Answer["mode_used"], string> = { generative: "Génératif contrôlé", extractive: "Extractif", clarification: "Clarification", abstention: "Abstention" };
const statuses: Record<string, string> = { answered: "Réponse complète", partial: "Réponse partielle", needs_clarification: "À préciser", insufficient_evidence: "Preuves insuffisantes", degraded: "Indisponibilité" };
const fallbackLabels: Record<string, string> = { disabled: "génération désactivée", unavailable: "service LLM indisponible", timeout: "délai LLM dépassé", invalid: "sortie générative invalide", revalidation_failed: "preuves à revérifier" };
const displayAmount = (amount: string) => amount.includes(".") ? amount.replace(/0+$/, "").replace(/\.$/, "") : amount;

export function RecipeAssistant() {
  const [history, setHistory] = useState<Exchange[]>([]);
  const [question, setQuestion] = useState("");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [conversationId, setConversationId] = useState<string>();
  const latest = useRef<HTMLDivElement>(null);

  async function send(text: string, selection: Selection = {}) {
    if (!text.trim() || busy) return;
    setBusy(true);
    setQuestion("");
    setReference("");
    setHistory(items => [...items, { question: text }]);
    try {
      const answer = await api<Answer>(agentRecipe ? "/ai/agent/answers" : "/ai/conversation/answers", {
        method: "POST", body: JSON.stringify({ request_id: crypto.randomUUID(), question: text,
          ...(agentRecipe ? { conversation_id: conversationId, choice_id: selection.choice_id } : selection) }),
        signal: AbortSignal.timeout(48000),
      });
      if (agentRecipe && answer.conversation_id) setConversationId(answer.conversation_id);
      setHistory(items => items.map((item, i) => i === items.length - 1 ? { ...item, answer } : item));
    } catch (error) {
      setHistory(items => items.map((item, i) => i === items.length - 1 ? { ...item, error: error instanceof Error ? error.message : "La recette est indisponible." } : item));
    } finally {
      setBusy(false);
      window.setTimeout(() => latest.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
    }
  }

  function choose(exchange: Exchange, choice: Choice) {
    if (agentRecipe) {
      void send(choice.label, { choice_id: choice.id });
      return;
    }
    const answer = exchange.answer!;
    const selection: Selection = { turn_id: answer.result?.clarification?.turn_id };
    if (answer.discriminator === "product" && choice.reference) selection.reference = choice.reference;
    else if (answer.discriminator === "packaging") selection.packaging_id = choice.id;
    else if (answer.discriminator === "location") selection.location_id = choice.id;
    void send(exchange.question, selection);
  }

  return <section className="recipe-chat">
    <header className="recipe-chat-head">
      <div className="recipe-chat-icon"><Sparkles size={24} /></div>
      <div><h1>Assistant fournitures</h1><p>Recette fictive · Français, arabe, Darija et langage mixte</p></div>
      <button className="recipe-reset" disabled={busy} onClick={() => { setHistory([]); setConversationId(undefined); }}><RotateCcw size={17} /> Nouvelle conversation</button>
    </header>
    <div className="recipe-chat-notice"><ShieldCheck size={17} /> Consultation en lecture seule. Chaque valeur métier et citation est vérifiée.</div>
    <div className="recipe-thread" aria-live="polite">
      {!history.length && <div className="recipe-welcome"><h2>Comment puis-je vous aider ?</h2><p>Consultez le stock, les conditionnements et les conditions de retour.</p><div className="recipe-examples">{(agentRecipe ? ["Bghit 3 cartons dyal stylos BIC.", "Wach n9der nrje3 ECOLE-STY-1 ila 7ellit emballage ?"] : examples).map(text => <button key={text} onClick={() => void send(text)} disabled={busy} dir="auto">{text}</button>)}</div></div>}
      {history.map((exchange, i) => <div key={i} ref={i === history.length - 1 ? latest : undefined} className="recipe-exchange">
        <div className="recipe-user" dir="auto">{exchange.question}</div>
        {exchange.error && <div role="alert" className="recipe-error">{exchange.error}</div>}
        {exchange.answer && <article className="recipe-answer">
          <div className="recipe-answer-meta"><Sparkles size={16} /><strong>{modes[exchange.answer.mode_used]}</strong><span>{statuses[exchange.answer.status] || exchange.answer.status}</span><span>{exchange.answer.intent.language}</span></div>
          {agentRecipe && exchange.answer.interrupted && i === history.length - 1 && <p className="recipe-fallback">Conversation en attente de votre précision. Choisissez une option ou répondez dans le champ de saisie.</p>}
          {exchange.answer.fallback_reason && <p className="recipe-fallback">Repli : {fallbackLabels[exchange.answer.fallback_reason] || exchange.answer.fallback_reason}</p>}
          <div className="recipe-text" dir="auto">{exchange.answer.text}</div>
          {exchange.answer.result?.parts.map(part => <div key={part.topic} className="recipe-evidence">
            {part.evidence.facts.map(fact => <div key={fact.snapshot_id + part.topic} className="recipe-fact"><strong>{displayAmount(fact.amount)} {fact.unit}</strong><span>{part.topic === "stock" ? "Disponibilité" : "Conditionnement"} · {new Date(fact.observed_at).toLocaleString("fr-FR")}</span><small>Snapshot {fact.snapshot_id.slice(0,8)} · révision {fact.revision}</small></div>)}
            {part.evidence.passages.map(passage => <details key={passage.evidence_id} className="recipe-citation"><summary><BookOpen size={15} /> {passage.source_id}@{passage.revision} · {passage.section}</summary><p dir="auto">{passage.excerpt}</p><small>Offsets canoniques {passage.start}–{passage.end}</small></details>)}
          </div>)}
          {exchange.answer.choices.length > 0 && <div className="recipe-choices">{exchange.answer.choices.map(choice => <button disabled={busy || i !== history.length - 1 || !exchange.answer?.discriminator} key={choice.id} onClick={() => choose(exchange, choice)}>{choice.label}{choice.reference && ` · ${choice.reference}`}</button>)}</div>}
          {!agentRecipe && i === history.length - 1 && exchange.answer.discriminator === "product" && !exchange.answer.choices.length && <form className="recipe-clarify" onSubmit={event => { event.preventDefault(); void send(exchange.question, { reference, turn_id: exchange.answer?.result?.clarification?.turn_id }); }}><label htmlFor="recipe-reference">Référence du produit</label><input id="recipe-reference" value={reference} onChange={e => setReference(e.target.value)} placeholder="ECOLE-STY-1" required /><button disabled={busy}>Préciser</button></form>}
        </article>}
        {!exchange.answer && !exchange.error && <div className="recipe-wait">Recherche des preuves et préparation de la réponse…</div>}
      </div>)}
    </div>
    <form className="recipe-composer" onSubmit={event => { event.preventDefault(); void send(question); }}><textarea aria-label="Votre question" rows={2} maxLength={1000} dir="auto" placeholder="Posez une question sur les fournitures…" value={question} onChange={e => setQuestion(e.target.value)} disabled={busy} /><button type="submit" disabled={busy || !question.trim()}><Send size={19} /><span>Envoyer</span></button></form>
  </section>;
}
