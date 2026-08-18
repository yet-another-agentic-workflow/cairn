import 'package:fixture/notes/note.dart';
import 'package:fixture/store/note_store.dart';

void main() {
  const Note('one', 'first').save(NoteStore());
}
