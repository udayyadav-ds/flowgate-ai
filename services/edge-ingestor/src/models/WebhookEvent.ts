import mongoose, { Schema, Document } from 'mongoose';

export type EventStatus = 'received' | 'processing' | 'failed' | 'diagnosed' | 'replayed';

export interface IWebhookEvent extends Document {
  eventId: string;
  source: string;
  eventType: string;
  status: EventStatus;
  signatureValid: boolean;
  headers: Record<string, string | string[] | undefined>;
  payload: Record<string, unknown>;
  patchedPayload?: Record<string, unknown>;
  errorMessage?: string;
  aiDiagnosis?: string;
  retryCount: number;
  createdAt: Date;
  updatedAt: Date;
}

const WebhookEventSchema = new Schema<IWebhookEvent>(
  {
    eventId: { type: String, required: true, unique: true, index: true },
    source: { type: String, required: true, index: true },
    eventType: { type: String, required: true, default: 'unknown' },
    status: {
      type: String,
      enum: ['received', 'processing', 'failed', 'diagnosed', 'replayed'],
      default: 'received',
      index: true,
    },
    signatureValid: { type: Boolean, required: true },
    headers: { type: Schema.Types.Mixed, required: true },
    payload: { type: Schema.Types.Mixed, required: true },
    patchedPayload: { type: Schema.Types.Mixed },
    errorMessage: { type: String },
    aiDiagnosis: { type: String },
    retryCount: { type: Number, default: 0 },
  },
  { timestamps: true }
);

WebhookEventSchema.index({ createdAt: 1 }, { expireAfterSeconds: 1209600 });

export const WebhookEvent = mongoose.model<IWebhookEvent>('WebhookEvent', WebhookEventSchema);
