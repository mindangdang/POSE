import { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import type { Preference } from './types';
import { createPreference as createPreferenceRequest, deletePreference as deletePreferenceRequest,
  listPreferences, updatePreference as updatePreferenceRequest } from './api';
function errorMessage(cause: unknown, fallback: string): string { return cause instanceof Error ? cause.message : fallback; }
export function usePreferenceEditor(setError: (value: string) => void) {
  const [showPreferences, setShowPreferences] = useState(false);
  const [preferences, setPreferences] = useState<Preference[]>([]);
  const [newAttribute, setNewAttribute] = useState('');
  const [newValue, setNewValue] = useState('');
  const loadPreferences = useCallback(async () => {
    try {
      const items = await listPreferences();
      setPreferences(items);
    } catch (cause) {
      setError(errorMessage(cause, '선호를 불러오지 못했습니다.'));
    }
  }, [setError]);

  useEffect(() => {
    if (showPreferences) void loadPreferences();
  }, [showPreferences, loadPreferences]);

  const addPreference = async (event: FormEvent) => {
    event.preventDefault();
    if (!newAttribute.trim() || !newValue.trim()) return;
    try {
      await createPreferenceRequest(newAttribute.trim(), newValue.trim());
      setNewAttribute('');
      setNewValue('');
      await loadPreferences();
    } catch (cause) {
      setError(errorMessage(cause, '선호를 저장하지 못했습니다.'));
    }
  };

  const updatePreference = async (preference: Preference, patch: Partial<Preference>) => {
    try {
      await updatePreferenceRequest(preference, patch);
      await loadPreferences();
    } catch (cause) {
      setError(errorMessage(cause, '선호를 수정하지 못했습니다.'));
    }
  };

  const deletePreference = async (preference: Preference) => {
    try {
      await deletePreferenceRequest(preference);
      await loadPreferences();
    } catch (cause) {
      setError(errorMessage(cause, '선호를 삭제하지 못했습니다.'));
    }
  };

  return { showPreferences, setShowPreferences, preferences, newAttribute, setNewAttribute,
    newValue, setNewValue, loadPreferences, addPreference, updatePreference, deletePreference };
}
