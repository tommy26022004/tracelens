import type { AnalysisResponse } from './types';

export function analysisLimitations(result: AnalysisResponse): string[] {
    const limitations: string[] = [];
    const messages = result.errors.map((error) => error.message.toLowerCase());
    if (messages.some((message) => message.includes('deterministic 5c fallback'))) {
        limitations.push('The 5C assessment used a rule-based fallback after an AI error. Verify each rating against the original documents.');
    }
    if (messages.some((message) => message.includes('deterministic summary fallback'))) {
        limitations.push('The summary used a rule-based fallback after an AI error. It is not a completed AI-generated summary.');
    }
    if (result.retrieval?.status === 'partial' || result.retrieval?.status === 'error') {
        limitations.push('Supporting evidence was retrieved only partly. An unavailable excerpt does not mean the document is absent.');
    }
    return limitations;
}
