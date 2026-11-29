import { useRef, useState } from 'react';
import { sendResultFeedback } from './api';
import { FEEDBACK_REASONS } from './types';
import type { Result } from './types';

export function useProductFeedback(searchId: string | null, setError: (error: string) => void) {
  const [feedbackReason, setFeedbackReason] = useState(FEEDBACK_REASONS[0]);
  const [feedbackScope, setFeedbackScope] = useState<'session' | 'related_searches'>('session');
  const [feedbackNotice, setFeedbackNotice] = useState('');
  const keys = useRef(new Map<string, string>());
  const pending = useRef(new Set<string>());
  const delivered = useRef(new Set<string>());
  const activeSearch = useRef(searchId);
  activeSearch.current = searchId;
  const sendFeedback = async (result: Result, type: 'RESULT_LIKE' | 'RESULT_DISLIKE' | 'RESULT_SAVE' | 'RESULT_DISMISS') => {
    if (!searchId) return;
    const key = [searchId, result.document.document_id, type, feedbackScope, feedbackReason].join(':');
    if (pending.current.has(key) || delivered.current.has(key)) return;
    const idempotencyKey = keys.current.get(key) ?? crypto.randomUUID();
    keys.current.set(key, idempotencyKey);
    pending.current.add(key);
    setFeedbackNotice('');
    try {
      await sendResultFeedback(searchId, result, type, feedbackReason, feedbackScope, idempotencyKey);
      delivered.current.add(key);
      if (activeSearch.current === searchId) setFeedbackNotice('피드백을 저장했습니다.');
    } catch (cause) {
      if (activeSearch.current === searchId) setError(cause instanceof Error ? cause.message : '피드백을 저장하지 못했습니다.');
    } finally { pending.current.delete(key); }
  };
  return { feedbackReason, setFeedbackReason, feedbackScope, setFeedbackScope, feedbackNotice, setFeedbackNotice, sendFeedback };
}
