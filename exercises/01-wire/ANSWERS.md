# Exercise 01: answers to Check yourself

1. No. `RUN_ERROR` is a well-formed event in which the producer reports its own failure. The
   consumer accepts the stream, must surface the failure to the application, and must not report
   the run as successful
   (`vendor:docs/spec/1.0/events/lifecycle.mdx:126` "surface the failure to application code").
   Nor may it present that as a rejected stream, or the reverse
   (`vendor:docs/spec/1.0/events/lifecycle.mdx:241` "MUST NOT present one as the other").
2. A run can fail before it begins, and there has to be a way to say so
   (`vendor:docs/spec/1.0/events/lifecycle.mdx:16` "`RUN_ERROR` is admitted first because a").
3. `None`: nothing received so far breaks an ordering rule. The run is truncated, which the
   function's result does not express. The consumer must not invent a `RUN_FINISHED` for it
   (`vendor:docs/spec/1.0/basic/transports/index.mdx:53` "MUST NOT synthesize a `RUN_FINISHED`").
4. The same `messageId` may be opened again, and new content appends to it
   (`vendor:docs/spec/1.0/events/text-messages.mdx:55` "closed, not sealed"). Its content cannot
   be changed by content or end events while it is closed
   (`vendor:docs/spec/1.0/events/text-messages.mdx:62` "change a closed message's content"),
   though a later `MESSAGES_SNAPSHOT` may restate the whole message.
