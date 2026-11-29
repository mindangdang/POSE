import type { usePreferenceEditor } from './usePreferenceEditor';
export function PreferencePanel(props: ReturnType<typeof usePreferenceEditor>) {
  const { showPreferences, preferences, loadPreferences, newAttribute, setNewAttribute, newValue, setNewValue, addPreference, updatePreference, deletePreference } = props;
  return <>      {showPreferences && (
        <section className="rounded-3xl border border-black/10 bg-white p-5">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-bold">내 검색 선호</h2>
              <p className="text-sm text-black/55">명시적·추론된 선호와 적용 범위를 확인하고 관리합니다.</p>
            </div>
            <button onClick={() => void loadPreferences()} className="text-sm underline">새로고침</button>
          </div>
          <form onSubmit={(event) => void addPreference(event)} className="mt-4 grid gap-2 sm:grid-cols-[1fr_2fr_auto]">
            <input value={newAttribute} onChange={(event) => setNewAttribute(event.target.value)} placeholder="속성 (예: 소음)" className="rounded-xl border border-black/15 px-3 py-2 text-sm" />
            <input value={newValue} onChange={(event) => setNewValue(event.target.value)} placeholder="선호 내용 (예: 조용한 공간)" className="rounded-xl border border-black/15 px-3 py-2 text-sm" />
            <button className="rounded-xl bg-black px-4 py-2 text-sm font-semibold text-white">추가</button>
          </form>
          <div className="mt-4 divide-y divide-black/10">
            {preferences.map((item) => (
              <div key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <p className="font-semibold">{item.attribute}: {item.value}</p>
                  <input aria-label={item.attribute + ' 선호 내용'} defaultValue={item.value}
                    onBlur={(event) => { if (event.target.value.trim() && event.target.value !== item.value) void updatePreference(item, { value: event.target.value.trim() }); }}
                    className="mt-1 rounded-lg border border-black/15 px-2 py-1 text-sm" />
                  <p className="text-xs text-black/50">{item.source === 'explicit' ? '직접 설정' : '행동에서 추론'} · {item.scope} · 중요도 {item.weight.toFixed(2)}</p>
                </div>
                <div className="flex items-center gap-2">
                  <button onClick={() => void updatePreference(item, { polarity: item.polarity === 'positive' ? 'negative' : 'positive' })} className="rounded-full border px-2 py-1 text-xs">{item.polarity === 'positive' ? '선호' : '비선호'}</button>
                  <input aria-label={item.attribute + ' 중요도'} type="range" min="0" max="1" step="0.05" value={item.weight} onChange={(event) => void updatePreference(item, { weight: Number(event.target.value) })} />
                  <button onClick={() => void deletePreference(item)} className="rounded-full px-3 py-1 text-sm text-red-700 hover:bg-red-50">삭제</button>
                </div>
              </div>
            ))}
            {preferences.length === 0 && <p className="py-4 text-sm text-black/50">저장된 선호가 없습니다.</p>}
          </div>
        </section>
      )}
</>;
}
