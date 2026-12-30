import { useState } from 'react';
import { api } from '../services/api';

interface Pairing { code: string; seconds: number; addresses: string[]; port: number }

export default function PhonePairing() {
  const [pairing, setPairing] = useState<Pairing>();
  const [message, setMessage] = useState('');

  const run = (action: () => Promise<void>) => action().catch((e: Error) => setMessage(e.message));
  const create = () => run(async () => { setPairing(await api<Pairing>('/mobile/code', 'POST')); setMessage(''); });
  const forget = () => run(async () => {
    await api('/mobile/devices', 'DELETE');
    setPairing(undefined);
    setMessage('All phones are unpaired.');
  });

  return (
    <fieldset className="panel">
      <legend>Phone</legend>
      {pairing && (
        <>
          <p>Pairing code (valid {pairing.seconds / 60} minutes):</p>
          <p style={{ fontSize: '2rem', letterSpacing: '0.3em' }}>{pairing.code}</p>
          <p>Laptop address: {pairing.addresses.join('  or  ') || 'not connected to a network'}</p>
        </>
      )}
      <button type="button" onClick={create}>Pair a phone</button>
      <button type="button" onClick={forget}>Unpair all phones</button>
      {message && <p className="hint">{message}</p>}
      <p className="hint">The phone and laptop must be on the same network. Traffic is not encrypted, so use a network you trust.</p>
    </fieldset>
  );
}
