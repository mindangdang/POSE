import { PreferencePanel } from './PreferencePanel';
import { ProductCard } from './ProductCard';
import type { Criterion } from './types';
import { useProductSearch } from './useProductSearch';

const STATUS_LABELS: Record<string, string> = {
  queued: '검색 대기 중', running: '상품 찾는 중', completed: '검색 완료', partial: '일부 결과만 확인했습니다',
  failed: '검색에 실패했습니다', cancelled: '검색을 취소했습니다', clarification_required: '추가 정보가 필요합니다',
};
const EVENT_LABELS: Record<string, string> = { INTENT_PARSED: '의도 확인', CANDIDATES_FOUND: '상품 후보 수집', RANKING_UPDATED: '순위 반영' };

export function ProductSearchPage({ onUseLegacy }: { onUseLegacy: () => void }) {
  const search = useProductSearch();
  const {
    query, setQuery, personalization, setPersonalization, searchId, searchState,
    criteria, exclusions, criteriaEdited, location, setLocation, busy, error,
    feedbackReason, setFeedbackReason, feedbackScope, setFeedbackScope,
    feedbackNotice, showPreferences, setShowPreferences, preferences,
    newAttribute, setNewAttribute, newValue, setNewValue, events, results,
    loadPreferences, submitSearch, cancelSearch, sendFeedback, clarify,
    updateCriterion, removeCriterion, addPreference, updatePreference, deletePreference,
  } = search;

  return (
    <div className="mx-auto max-w-5xl space-y-8 py-10 text-black">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.25em] text-black/45">POSE · Product search</p>
          <h1 className="mt-2 text-4xl font-extrabold tracking-tight sm:text-5xl">어떤 상품이 필요한가요?</h1>
          <p className="mt-3 max-w-2xl text-sm text-black/60">필요한 기능과 취향을 알려주세요. 상품과 판매 정보를 함께 확인할 수 있습니다.</p>
        </div>
        <button className="rounded-full border border-black/15 px-4 py-2 text-sm hover:bg-black/5" onClick={onUseLegacy}>
          패션 검색 열기
        </button>
      </header>

      <form onSubmit={(event) => void submitSearch(event)} className="rounded-3xl border border-black/10 bg-white p-4 shadow-sm sm:p-6">
        <label className="sr-only" htmlFor="pose-query">검색어</label>
        <textarea
          id="pose-query"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="예: 5만원 이하의 미니멀한 출퇴근 가방"
          rows={3}
          className="w-full resize-y border-0 bg-transparent text-lg outline-none placeholder:text-black/35"
        />
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-black/10 pt-4">
          <label className="inline-flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={personalization}
              onChange={(event) => setPersonalization(event.target.checked)}
              className="accent-black"
            />
            내 선호 반영
          </label>
          <div className="flex gap-2">
            <button type="button" onClick={() => setShowPreferences((current) => !current)} className="rounded-full px-4 py-2 text-sm hover:bg-black/5">
              {showPreferences ? '선호 닫기' : '선호 관리'}
            </button>
            {busy ? (
              <button type="button" onClick={() => void cancelSearch()} className="rounded-full bg-black px-5 py-2 text-sm font-semibold text-white">검색 취소</button>
            ) : (
              <button type="submit" disabled={!query.trim()} className="rounded-full bg-black px-5 py-2 text-sm font-semibold text-white disabled:opacity-40">검색</button>
            )}
          </div>
        </div>
      </form>

      <PreferencePanel {...search} />

      {(busy || events.length > 0) && (
        <div className="flex flex-wrap items-center gap-2 text-sm text-black/55" aria-live="polite">
          <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-emerald-500" />
          <span>{STATUS_LABELS[searchState?.status ?? 'queued'] ?? '검색 준비 중'}</span>
          {[...new Set(events)].filter(item => EVENT_LABELS[item]).slice(-3).map((item) => <span key={item} className="rounded-full bg-black/5 px-2 py-1 text-xs">{EVENT_LABELS[item]}</span>)}
        </div>
      )}

      {error && <div role="alert" className="rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">{error}</div>}
      {feedbackNotice && <p role="status" className="text-sm text-emerald-700">{feedbackNotice}</p>}

      {searchState?.intent && (
        <section className="rounded-3xl border border-black/10 bg-stone-50 p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold">검색 의도</h2>
              <p className="mt-1 text-sm text-black/60">{searchState.intent.objective}</p>
              <p className="mt-1 text-xs text-black/45">검색어: {searchState.intent.rewritten_query}</p>
            </div>
            <span className="rounded-full bg-white px-3 py-1 text-xs font-semibold">{searchState.preferences_used?.length ?? 0}개 선호 반영</span>
          </div>
          {searchState.intent.clarification_required && (
            <div className="mt-4 flex flex-wrap gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3">
              <div className="min-w-[220px] flex-1">
                <p className="text-sm font-semibold">추가 정보가 필요합니다</p>
                <p className="text-xs text-black/60">{searchState.intent.unresolved_information.join(' · ')}</p>
              </div>
              <input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="검색할 위치" className="rounded-lg border border-black/15 px-3 py-2 text-sm" />
              <button onClick={() => void clarify()} disabled={!location.trim()} className="rounded-lg bg-black px-4 py-2 text-sm text-white disabled:opacity-40">위치 반영</button>
            </div>
          )}
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            <CriterionEditor title="명시적 조건 및 추론 조건" items={criteria} onChange={(id, patch) => updateCriterion(id, patch, false)} onRemove={(id) => removeCriterion(id, false)} />
            <CriterionEditor title="제외 조건" items={exclusions} onChange={(id, patch) => updateCriterion(id, patch, true)} onRemove={(id) => removeCriterion(id, true)} />
          </div>
          {(criteriaEdited || exclusions.length > 0) && (
            <button onClick={() => void submitSearch()} disabled={busy} className="mt-4 rounded-full border border-black/20 px-4 py-2 text-sm font-semibold hover:bg-white disabled:opacity-40">
              수정한 조건으로 다시 검색
            </button>
          )}
        </section>
      )}

      {searchState?.errors?.map((item, index) => <p key={index} className="text-sm text-amber-700">{item}</p>)}
      {searchState?.warnings?.map((item, index) => <p key={`warning-${index}`} className="text-sm text-amber-700">{item}</p>)}
      {searchState && searchState.excluded_result_count ? <p className="text-sm text-black/55">필수 조건 위반으로 제외한 결과 {searchState.excluded_result_count}개</p> : null}

      <div className="grid gap-4 md:grid-cols-2">
        {results.map((result) => (
          <ProductCard key={result.document.document_id} result={result} sendFeedback={sendFeedback}
            feedbackReason={feedbackReason} setFeedbackReason={setFeedbackReason}
            feedbackScope={feedbackScope} setFeedbackScope={setFeedbackScope} />
        ))}
        {searchState && !busy && results.length === 0 && searchState.status !== 'clarification_required' && (
          <div className="rounded-3xl border border-dashed border-black/20 p-10 text-center">
            <h2 className="font-bold">조건에 맞는 결과를 찾지 못했습니다.</h2>
            <p className="mt-2 text-sm text-black/55">필수 조건을 완화하거나 검색어를 바꾸어 다시 시도해 보세요.</p>
          </div>
        )}
      </div>
    </div>
  );
}

function CriterionEditor({
  title,
  items,
  onChange,
  onRemove,
}: {
  title: string;
  items: Criterion[];
  onChange: (id: string, patch: Partial<Criterion>) => void;
  onRemove: (id: string) => void;
}) {
  return (
    <div className="rounded-2xl border border-black/10 bg-white p-4">
      <h3 className="text-sm font-bold">{title}</h3>
      {items.length === 0 && <p className="mt-2 text-xs text-black/45">표시할 조건이 없습니다.</p>}
      <div className="mt-2 space-y-2">
        {items.map((item) => (
          <div key={item.id} className="rounded-xl bg-stone-50 p-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] text-black/50">{item.source === 'explicit' ? '명시적' : item.source === 'user_memory' ? '사용자 선호' : '추론'} · {item.attribute}</span>
              <button onClick={() => onRemove(item.id)} className="text-xs text-red-700">삭제</button>
            </div>
            <input
              value={Array.isArray(item.value) ? item.value.join(', ') : String(item.value)}
              onChange={(event) => onChange(item.id, { value: typeof item.value === 'number' ? Number(event.target.value) : typeof item.value === 'boolean' ? event.target.value === 'true' : event.target.value, source: 'explicit' })}
              aria-label={item.attribute + ' 조건'}
              className="mt-1 w-full rounded-lg border border-black/10 bg-white px-2 py-1.5 text-sm"
            />
            <label className="mt-2 inline-flex items-center gap-2 text-xs">
              <input type="checkbox" checked={item.is_hard_constraint} onChange={(event) => onChange(item.id, { is_hard_constraint: event.target.checked, source: 'explicit' })} className="accent-black" />
              필수 조건
            </label>
          </div>
        ))}
      </div>
    </div>
  );
}
