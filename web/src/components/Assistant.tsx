import { useMutation } from '@tanstack/react-query';
import { ChevronRight, FileText, OctagonAlert } from 'lucide-react';
import { useState, type SubmitEvent } from 'react';
import { api, type Answer } from '@/lib/api';
import { bearingName, clock, PERIOD_S } from '@/lib/format';
import { Button, ButtonLink } from './Button';
import { Failure, Skeleton } from './Notice';
import styles from './Assistant.module.css';

const EVIDENCE_SHOWN = 5;

/** Bring a new draft into view inside its rail, without moving the page. */
function showDraft(draft: HTMLElement | null) {
  const rail = draft?.closest('aside');
  if (!draft || !rail || rail.scrollHeight <= rail.clientHeight) {
    draft?.scrollIntoView({ block: 'nearest' });
    return;
  }
  const margin = Number.parseFloat(getComputedStyle(draft).scrollMarginTop) || 0;
  rail.scrollTop += draft.getBoundingClientRect().top - rail.getBoundingClientRect().top - margin;
}

interface Props {
  bearingId: string;
  window: number;
  paused: boolean;
}

export function Assistant({ bearingId, window, paused }: Props) {
  const [question, setQuestion] = useState('');
  const explain = useMutation({
    mutationFn: async (asked: { window: number; question: string }) => ({
      at: asked.window,
      answer: await api.explain(bearingId, asked.window, asked.question),
    }),
  });
  const order = useMutation({
    mutationFn: async (at: number) => ({ at, order: await api.workOrder(bearingId, at) }),
  });
  const ask = (event: SubmitEvent) => {
    event.preventDefault();
    explain.mutate({ window, question });
  };

  return (
    <section id="assistant" className={styles.panel} aria-label="Assistant">
      <h2>Assistant</h2>
      <form onSubmit={ask} className={styles.form}>
        <label className="visually-hidden" htmlFor="question">
          Question about this bearing
        </label>
        <input
          id="question"
          name="question"
          autoComplete="off"
          value={question}
          maxLength={500}
          placeholder="Ask, or leave empty for an explanation…"
          onChange={(event) => {
            setQuestion(event.target.value);
          }}
        />
        <Button type="submit" kind="primary" disabled={explain.isPending}>
          {question.trim() ? 'Ask' : 'Explain'}
        </Button>
      </form>

      <div aria-live="polite" className={styles.result}>
        {explain.isPending && (
          <div className={styles.wait}>
            <p className="muted">Reading the measurements and the notes…</p>
            <Skeleton height={14} />
            <Skeleton height={14} width="80%" />
          </div>
        )}
        {explain.isError && (
          <Failure
            error={explain.error}
            onRetry={() => {
              explain.mutate({ window, question });
            }}
          />
        )}
        {explain.data && <Explanation at={explain.data.at} answer={explain.data.answer} />}
      </div>

      <div className={styles.order}>
        <Button
          onClick={() => {
            order.mutate(window);
          }}
          disabled={!paused || order.isPending}
        >
          <FileText size={15} aria-hidden />
          {order.data ? 'Draft it again' : 'Draft a work order'}
        </Button>
        {!paused && <span className="muted">Pause the replay first</span>}
      </div>
      {order.isError && (
        <Failure
          error={order.error}
          onRetry={() => {
            order.mutate(window);
          }}
        />
      )}
      {order.data && (
        <article
          key={order.data.order.number}
          className={styles.draft}
          aria-label="Draft work order"
          ref={showDraft}
        >
          <header>
            <h3>Work order, {bearingName(order.data.order.bearing_id)}</h3>
            <span className={styles.priority} data-priority={order.data.order.priority}>
              {order.data.order.priority === 'urgent' && (
                <OctagonAlert size={14} strokeWidth={2} aria-hidden />
              )}
              {order.data.order.priority}
            </span>
          </header>
          <p className={styles.deadline}>{order.data.order.deadline}</p>
          <p>{order.data.order.summary}</p>
          {order.data.order.reliability && <p className="muted">{order.data.order.reliability}</p>}
          <dl>
            {order.data.order.evidence.slice(0, EVIDENCE_SHOWN).map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd className="data">{value}</dd>
              </div>
            ))}
          </dl>
          <ol>
            {order.data.order.tasks.map((task) => (
              <li key={task}>{task}</li>
            ))}
          </ol>
          <footer>
            <ButtonLink
              href={api.workOrderPdf(bearingId, order.data.at, order.data.order.created_at)}
            >
              Open the PDF
            </ButtonLink>
            <span className="muted">
              Draft for a technician to approve
              <br />
              <span className="data">{order.data.order.number}</span>
            </span>
          </footer>
        </article>
      )}
    </section>
  );
}

function Explanation({ at, answer }: { at: number; answer: Answer }) {
  const numbers = new Map(answer.citations.map((citation, index) => [citation.id, index + 1]));
  return (
    <div className={styles.answer}>
      <p className="muted data">At {clock(at * PERIOD_S)}</p>
      {answer.sentences.map((sentence) => (
        <p key={sentence.text}>
          {sentence.text}
          {sentence.notes.map((note) => (
            <a key={note} href={`#note-${note}`} className={styles.mark}>
              <span className="visually-hidden">Source </span>
              {numbers.get(note)}
            </a>
          ))}
        </p>
      ))}
      {!answer.sentences.some((sentence) => sentence.text.includes('cannot be identified')) && (
        <p className={styles.limit}>{answer.limitation}</p>
      )}
      <ol className={styles.sources}>
        {answer.citations.map((citation) => (
          <li key={citation.id} id={`note-${citation.id}`}>
            <details>
              <summary>
                <ChevronRight size={14} aria-hidden />
                <span className="data">{numbers.get(citation.id)}</span> {citation.title}
              </summary>
              <p>{citation.text}</p>
              <p className="muted">{citation.source}</p>
            </details>
          </li>
        ))}
      </ol>
      {answer.origin === 'template' && (
        <p className="muted">Written by rules, without a language model.</p>
      )}
    </div>
  );
}
