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
            "X-Inbound-Secret": env.INBOUND_SECRET,
            "CF-Access-Client-Id": env.ACCESS_CLIENT_ID,
            "CF-Access-Client-Secret": env.ACCESS_CLIENT_SECRET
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
      await message.forward(env.FALLBACK_ADDRESS);
    }
  }
};
export {
  worker_default as default
};
//# sourceMappingURL=worker.js.map

