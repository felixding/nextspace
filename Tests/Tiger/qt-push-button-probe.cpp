/* Unmodified QWidget push buttons with natural layout. */
#include <QApplication>
#include <QCheckBox>
#include <QDialog>
#include <QHBoxLayout>
#include <QLabel>
#include <QLineEdit>
#include <QPushButton>
#include <QVBoxLayout>
#include <cstdio>
int main(int argc,char **argv)
{
  QApplication app(argc,argv);
  QDialog dialog;dialog.setWindowTitle("Tiger Qt Buttons");
  auto *column=new QVBoxLayout(&dialog);auto *row=new QHBoxLayout;column->addLayout(row);
  auto *cancel=new QPushButton("Cancel"),*save=new QPushButton("Save"),*disabled=new QPushButton("Disabled");
  row->addWidget(cancel);row->addWidget(save);row->addWidget(disabled);save->setDefault(true);disabled->setEnabled(false);
  column->addWidget(new QCheckBox("Other control"));column->addWidget(new QLineEdit("Unsaved text"));
  auto *count=new QLabel("Actions: 0");column->addWidget(count);unsigned actions=0;
  for (auto *button:{cancel,save}) QObject::connect(button,&QPushButton::clicked,&dialog,[&,button] {
    count->setText(QString("Actions: %1").arg(++actions));std::printf("%s %u\n",button->text().toUtf8().constData(),actions);std::fflush(stdout);
  });
  dialog.show();return app.exec();
}
