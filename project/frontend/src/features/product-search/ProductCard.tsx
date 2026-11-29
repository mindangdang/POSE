import { FEEDBACK_REASONS } from './types';
import type { Result } from './types';

type FeedbackType = 'RESULT_LIKE' | 'RESULT_DISLIKE' | 'RESULT_SAVE' | 'RESULT_DISMISS';
type Props = {
  result: Result;
  sendFeedback: (result: Result, type: FeedbackType) => Promise<void>;
  feedbackReason: string;
  setFeedbackReason: (value: string) => void;
  feedbackScope: 'session' | 'related_searches';
  setFeedbackScope: (value: 'session' | 'related_searches') => void;
};

export function ProductCard({ result, sendFeedback, feedbackReason, setFeedbackReason, feedbackScope, setFeedbackScope }: Props) {
  const product = result.document.product;
  return <article className="overflow-hidden rounded-3xl border border-black/10 bg-white shadow-sm">
    {product?.image_urls[0] && <img src={product.image_urls[0]} alt={product.title} loading="lazy" referrerPolicy="no-referrer" className="h-60 w-full bg-stone-50 object-contain" />}
    <div className="space-y-3 p-5">
      <div className="flex items-center gap-2 text-xs text-black/50">
        <span>#{result.rank}</span><span>{product?.category}</span>
        <span className={result.verified ? 'text-emerald-800' : 'text-amber-800'}>{result.verified ? '근거 확인됨' : '확인 필요'}</span>
      </div>
      <h3 className="text-xl font-bold"><a href={result.document.canonical_url} target="_blank" rel="noreferrer">{product?.title || result.document.title}</a></h3>
      <p className="text-sm text-black/60">{product?.description || result.document.snippet}</p>
      {product?.offers.map((offer) => <div key={offer.offer_id} className="rounded-xl bg-stone-50 p-3 text-sm">
        <a href={offer.product_url} target="_blank" rel="noreferrer" className="font-semibold underline">{offer.merchant}에서 보기</a>
        <p>{offer.price === null ? '가격 확인 필요' : new Intl.NumberFormat('ko-KR', { style: 'currency', currency: offer.currency }).format(offer.price)}
          {' · '}{offer.availability === 'in_stock' ? '재고 있음 (관측 시점)' : offer.availability === 'out_of_stock' ? '품절 (관측 시점)' : '재고 확인 필요'}</p>
        <p className="mt-1 text-xs text-black/50">{offer.observed_at ? '가격·재고 확인: ' + new Date(offer.observed_at).toLocaleString('ko-KR') : '가격·재고 관측 시점 미확인'}</p>
        {offer.source === 'synthetic_fixture' && <p className="text-xs text-amber-800">합성 테스트 상품</p>}
      </div>)}
      <p className="text-sm"><strong>추천 이유:</strong> {result.reason}</p>
      {result.evaluations.map((item) => <p key={item.criterion_id} className="text-xs text-black/60">
        {item.status === 'satisfied' ? '충족' : item.status === 'violated' ? '위반' : '확인 안 됨'} · {item.evidence_excerpt || '확인할 근거가 없습니다'}
      </p>)}
      <div className="flex flex-wrap gap-2 border-t border-black/10 pt-3">
        {([['RESULT_LIKE', '좋아요'], ['RESULT_DISLIKE', '싫어요'], ['RESULT_SAVE', '저장'], ['RESULT_DISMISS', '제외']] as const).map(([type, label]) =>
          <button key={type} onClick={() => void sendFeedback(result, type)} className="rounded-full border border-black/10 px-3 py-1.5 text-xs hover:bg-black/5">{label}</button>)}
        <select aria-label="피드백 이유" value={feedbackReason} onChange={(event) => setFeedbackReason(event.target.value)} className="max-w-full rounded-full border px-2 py-1 text-xs">
          {FEEDBACK_REASONS.map(reason => <option key={reason}>{reason}</option>)}
        </select>
        <select aria-label="피드백 적용 범위" value={feedbackScope} onChange={(event) => setFeedbackScope(event.target.value as Props['feedbackScope'])} className="rounded-full border px-2 py-1 text-xs">
          <option value="session">이번 세션에만</option><option value="related_searches">관련 검색에 반영</option>
        </select>
      </div>
    </div>
  </article>;
}
