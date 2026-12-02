// worker.js
var worker_default = {
  async email(message, env, ctx) {
    try {
      const { readable, writable } = new FixedLengthStream(message.rawSize);
      const [res] = await Promise.all([
        fetch(env.RECEIVER_URL, {
          method: "POST",
          redirect: "manual",
          // an Access login redirect must count as a failure
          headers: {
            "Content-Type": "message/rfc822",
            "X-Envelope-From": message.from,
            "X-Envelope-To": message.to,
            "X-Inbound-Secret": await env.INBOUND_SECRET.get(),
            "CF-Access-Client-Id": await env.ACCESS_CLIENT_ID.get(),
            "CF-Access-Client-Secret": await env.ACCESS_CLIENT_SECRET.get()
          },
          body: readable
        }),
        message.raw.pipeTo(writable)
      ]);
      const detail = (await res.text()).slice(0, 300);
      if (res.status === 200 && detail === "queued") return;
      if (res.status === 422) {
        message.setReject(detail);
        return;
      }
      throw new Error(`receiver answered ${res.status}: ${detail}`);
    } catch (err) {
      console.log(`home delivery failed for ${message.to}: ${err}`);
      await message.forward(await env.FALLBACK_ADDRESS.get());
    }
  }
};
export {
  worker_default as default
};
//# sourceMappingURL=worker.js.map
