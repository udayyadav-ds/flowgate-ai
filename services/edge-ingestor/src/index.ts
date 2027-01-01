import express, { Request, Response } from 'express';
import mongoose from 'mongoose';
import helmet from 'helmet';
import dotenv from 'dotenv';
import crypto from 'crypto';
import { WebhookEvent } from './models/WebhookEvent.js';
import { verifyHmacSignature } from './utils/verifySignature.js';

dotenv.config();

const app = express();
const PORT = process.env.PORT || 4001;
const MONGO_URI = process.env.MONGO_URI || 'mongodb://localhost:27017/flowgate_ai';
const WEBHOOK_SECRET = process.env.WEBHOOK_SECRET || 'super_secret_signing_key';

interface RawBodyRequest extends Request {
  rawBody?: Buffer;
}

app.use(helmet());
app.use(
  express.json({
    limit: '2mb',
    verify: (req: RawBodyRequest, _res, buf) => {
      req.rawBody = buf;
    },
  })
);

app.get('/health', (_req: Request, res: Response) => {
  res.json({
    status: 'ok',
    service: 'edge-ingestor',
    dbState: mongoose.connection.readyState === 1 ? 'connected' : 'disconnected',
  });
});

app.post('/ingest/:source', async (req: RawBodyRequest, res: Response) => {
  const { source } = req.params;
  const signatureHeader = req.header('x-hub-signature-256') || req.header('x-webhook-signature');
  const rawBody = req.rawBody || Buffer.from(JSON.stringify(req.body));

  const signatureValid = verifyHmacSignature(rawBody, signatureHeader, WEBHOOK_SECRET);
  if (!signatureValid) {
    res.status(401).json({ error: 'Invalid webhook HMAC signature' });
    return;
  }

  const eventId =
    req.header('x-event-id') ||
    (typeof req.body?.id === 'string' ? req.body.id : `evt_${crypto.randomUUID()}`);

  const eventType =
    req.header('x-event-type') ||
    (typeof req.body?.event === 'string' ? req.body.event : req.body?.type || 'unknown');

  const hasSchemaDefect = !req.body?.customer_email || typeof req.body?.amount !== 'number';

  try {
    const doc = await WebhookEvent.create({
      eventId,
      source,
      eventType,
      status: hasSchemaDefect ? 'failed' : 'received',
      signatureValid: true,
      headers: req.headers,
      payload: req.body,
      errorMessage: hasSchemaDefect
        ? 'Downstream consumer rejected event: missing valid customer_email or numeric amount'
        : undefined,
    });

    res.status(202).json({
      accepted: true,
      eventId: doc.eventId,
      status: doc.status,
    });
  } catch (err: any) {
    if (err?.code === 11000) {
      res.status(200).json({ accepted: true, eventId, duplicate: true });
      return;
    }
    console.error('Ingest error:', err);
    res.status(500).json({ error: 'Internal ingestion failure' });
  }
});

app.get('/events', async (req: Request, res: Response) => {
  const filter: Record<string, unknown> = {};
  if (req.query.status) filter.status = req.query.status;
  if (req.query.source) filter.source = req.query.source;

  const events = await WebhookEvent.find(filter).sort({ createdAt: -1 }).limit(50).lean();
  res.json({ count: events.length, events });
});

async function start() {
  await mongoose.connect(MONGO_URI);
  console.log('Connected to MongoDB');
  app.listen(PORT, () => {
    console.log(`Edge Ingestor listening on http://localhost:${PORT}`);
  });
}

start().catch((err) => {
  console.error('Failed to start Edge Ingestor:', err);
  process.exit(1);
});
