import 'package:fixture/notes/note.dart';

/// One file per note, named by its id.
class NoteStore {
  void write(String id, String content) {}

  /// Tolerated: the store names the type it stores.
  Note? read(String id) => null;
}
