/* Ordinary stock Qt Cancel control and application-owned service probes. */
#include <QApplication>
#include <QDialog>
#include <QHBoxLayout>
#include <QVBoxLayout>
#include <QPushButton>
#include <QLineEdit>
#include <QMenu>
#include <QJsonObject>
#include <QJsonDocument>
#include <QSocketNotifier>
#include <QAccessible>
#include <QToolTip>
#include <QElapsedTimer>
#include <iostream>
#include <string>
#include <unistd.h>
#include <time.h>

static void emitJson(const QJsonObject &o) {
    std::cout << QJsonDocument(o).toJson(QJsonDocument::Compact).constData() << std::endl;
}
static qint64 timeUs() {
    timespec now;clock_gettime(CLOCK_MONOTONIC,&now);return qint64(now.tv_sec)*1000000+now.tv_nsec/1000;
}
int main(int argc,char **argv) {
    QApplication app(argc,argv);
    QDialog window;window.setWindowTitle("Cancel Qualification Qt");
    auto *column=new QVBoxLayout(&window);auto *row=new QHBoxLayout;column->addLayout(row);
    auto *cancel=new QPushButton("Cancel"),*save=new QPushButton("Save"),*disabled=new QPushButton("Disabled");
    for(auto *button:{cancel,save,disabled}) {
        button->setAutoDefault(false);
        row->addWidget(button);
    }
    disabled->setEnabled(false);save->setDefault(true);
    auto *entry=new QLineEdit("Unsaved text");column->addWidget(entry);window.resize(320,140);
    int actions=0,menuActions=0;bool appMenu=false;
    QMenu menu(&window);
    auto *item=menu.addAction("Application menu");
    QObject::connect(item,&QAction::triggered,&window,[&]{
        emitJson({{"event","menu-action"},{"actions",actions},{"menu_actions",++menuActions},{"time_us",double(timeUs())}});
    });
    QObject::connect(cancel,&QWidget::customContextMenuRequested,&window,[&](const QPoint &p){
        if(appMenu) menu.popup(cancel->mapToGlobal(p));
    });
    for(auto *button:{cancel,save,disabled}) QObject::connect(button,&QPushButton::clicked,&window,[&,button]{
        emitJson({{"event","action"},{"name",button->text()},{"held",button->isDown()},{"actions",++actions},{"menu_actions",menuActions},{"time_us",double(timeUs())}});
    });
    auto buttonState=[&](QPushButton *w) {
        QPoint p=w->mapTo(&window,QPoint(0,0));QSize natural=w->sizeHint();
        return QJsonObject{{"x",p.x()},{"y",p.y()},{"w",w->width()},{"h",w->height()},
            {"natural_w",natural.width()},{"natural_h",natural.height()},{"focused",w->hasFocus()},{"enabled",w->isEnabled()},
            {"key_view",bool(w->focusPolicy()&Qt::TabFocus)},
            {"default",w->isDefault()},{"visible",w->isVisible()},{"tooltip",w->toolTip()=="Cancel test tooltip"},
            {"identity",QString::number(reinterpret_cast<quintptr>(w),16)}};
    };
    auto handle=[&](const std::string &line){
        if(line=="state") emitJson({{"event","state"},{"actions",actions},{"menu_actions",menuActions},{"app_menu",appMenu},
            {"cancel",buttonState(cancel)},{"save",buttonState(save)},{"disabled",buttonState(disabled)},
            {"unsaved_preserved",entry->text()=="Unsaved text"},{"entry_focused",entry->hasFocus()},
            {"tooltip_visible",QToolTip::isVisible()},{"tooltip_text",QToolTip::text()}});
        else if(line=="ax-disabled-qt") {
            auto *accessible=QAccessible::queryAccessibleInterface(disabled);
            auto *action=accessible?accessible->actionInterface():nullptr;
            bool advertised=action&&action->actionNames().contains(QAccessibleActionInterface::pressAction());
            if(action)action->doAction(QAccessibleActionInterface::pressAction());
            emitJson({{"event","ax-disabled-qt"},{"advertised",advertised},{"disabled",accessible&&accessible->state().disabled}});
        }
        else if(line=="activate") cancel->click();
        else if(line=="activate-disabled") disabled->click();
        else if(line=="disable-cancel") cancel->setEnabled(false);
        else if(line=="enable-cancel") cancel->setEnabled(true);
        else if(line=="promote") cancel->setDefault(true);
        else if(line=="demote") save->setDefault(true);
        else if(line=="menu-on"){appMenu=true;cancel->setContextMenuPolicy(Qt::CustomContextMenu);}
        else if(line=="menu-off"){menu.hide();appMenu=false;cancel->setContextMenuPolicy(Qt::DefaultContextMenu);}
        else if(line=="tooltip-on") cancel->setToolTip("Cancel test tooltip");
        else if(line=="tooltip-off") cancel->setToolTip(QString());
        else if(line=="hide") cancel->hide();
        else if(line=="show") cancel->show();
        else if(line=="focus-entry") entry->setFocus();
        else if(line=="focus-cancel") cancel->setFocus();
        else if(line=="constrain") cancel->setFixedSize(96,34);
        else if(line=="quit") app.quit();
    };
    std::string pending;
    QSocketNotifier input(STDIN_FILENO,QSocketNotifier::Read,&window);
    QObject::connect(&input,&QSocketNotifier::activated,&window,[&]{
        char bytes[4096];ssize_t count=read(STDIN_FILENO,bytes,sizeof(bytes));
        if(count<=0){input.setEnabled(false);return;}
        pending.append(bytes,count);
        for(size_t end;(end=pending.find('\n'))!=std::string::npos;){
            auto line=pending.substr(0,end);pending.erase(0,end+1);handle(line);
        }
    });
    window.show();return app.exec();
}
