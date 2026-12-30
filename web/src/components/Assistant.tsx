import { useMutation } from '@tanstack/react-query';
import { FileText } from 'lucide-react';
import { useState, type SubmitEvent } from 'react';
import { api, type Answer } from '@/lib/api';
import { bearingName, clock } from '@/lib/format';
import { Button, ButtonLink } from './Button';
import { Failure, Skeleton } from './Notice';
import styles from './Assistant.module.css';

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
    <section className={styles.panel} aria-label="Assistant">
      <h2>Assistant</h2>
      <form onSubmit={ask} className={styles.form}>
        <label className="visually-hidden" htmlFor="question">
          Question about this bearing
        </label>
        <input
          id="question"
          value={question}
          maxLength={500}
          placeholder="Ask, or leave empty for an explanation"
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
            <p className="muted">Reading the measurements and the notes</p>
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
          Draft a work order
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
        <article className={styles.draft} aria-label="Draft work order">
          <header>
            <strong className="data">{order.data.order.number}</strong>
            <span>Draft for a technician to approve</span>
          </header>
          <p>
            {bearingName(order.data.order.bearing_id)}. {order.data.order.summary}
          </p>
          <p>
            <strong>{order.data.order.deadline}</strong>
          </p>
          <ol>
            {order.data.order.tasks.map((task) => (
              <li key={task}>{task}</li>
            ))}
          </ol>
          <ButtonLink href={api.workOrderPdf(bearingId, order.data.at)}>Open the PDF</ButtonLink>
        </article>
      )}
    </section>
  );
}

function Explanation({ at, answer }: { at: number; answer: Answer }) {
  const numbers = new Map(answer.citations.map((citation, index) => [citation.id, index + 1]));
  return (
    <div className={styles.answer}>
      <p className="muted data">At {clock(at * 10)}</p>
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
      <p className={styles.limit}>{answer.limitation}</p>
      <ol className={styles.sources}>
        {answer.citations.map((citation) => (
          <li key={citation.id} id={`note-${citation.id}`}>
            <details>
              <summary>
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
