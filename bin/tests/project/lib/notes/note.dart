import 'package:fixture/store/note_store.dart';

/// A note: an id, and its whole content.
///
/// Every write replaces. Nothing merges — ADR-0001 says why.
class Note {
  const Note(this.id, this.content);

  final String id;
  final String content;

  void save(NoteStore store) => store.write(id, content);
}
