# Exercise 00: answers to Check yourself

1. `protocolVersion`. The schema leaves it optional because its absence identifies a peer from
   before the protocol carried a version
   (`vendor:docs/spec/1.0/basic/run-input.mdx:29` "OPTIONAL in the schema, because absence").
   A client built for this version has to declare it, and may omit it only when it knows the
   producer predates the field
   (`vendor:docs/spec/1.0/basic/run-input.mdx:31` "declare the version it speaks here").
2. The whole conversation so far, in order: the earlier user messages and the agent's answers as
   well as the new one. The producer has no other way to learn them
   (`vendor:docs/spec/1.0/basic/run-input.mdx:39` "complete history it is being shown").
3. It depends on the pair. `tools` and `context` absent mean the same as empty
   (`vendor:docs/spec/1.0/basic/run-input.mdx:97` "An absent list and an empty list mean the same",
   `vendor:docs/spec/1.0/basic/run-input.mdx:110` "Absence means the same as emptiness").
   An absent `state` means the empty object
   (`vendor:docs/spec/1.0/basic/run-input.mdx:116` "An absent `state` means the empty object").
4. None. The input is rejected before `RUN_STARTED` through the transport's error path, so no
   stream exists for a `RUN_ERROR` to travel on
   (`vendor:docs/spec/1.0/basic/run-input.mdx:136` "is rejected before `RUN_STARTED`",
   `vendor:docs/spec/1.0/basic/run-input.mdx:138` "exists for a `RUN_ERROR` to travel on").
